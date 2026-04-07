"""
api/server.py - FastAPI Backend cho Academic Task Learning Agent.

Endpoints:
  POST /api/research          → Bắt đầu nghiên cứu, trả về task_id
  GET  /api/research/{id}     → Lấy trạng thái hiện tại + logs
  GET  /api/research/{id}/result → Lấy bài viết hoàn chỉnh
  DELETE /api/research/{id}   → Xóa task khỏi bộ nhớ
  GET  /api/health            → Health check

Luồng hoạt động:
  Client POST topic → Server tạo task + chạy agent trên thread riêng
  Client poll GET   → Server trả về logs + node status
  Client GET result → Server trả về final_report
"""

import os
import sys
import uuid
import threading
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

# Thêm thư mục gốc vào Python path
sys.path.insert(0, str(Path(__file__).parent.parent))
load_dotenv()

from academic_agent.graph import build_graph

# ─── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("api.server")

# ─── FastAPI App ──────────────────────────────────────────────────────────────
app = FastAPI(
    title="Academic Task Learning Agent API",
    description="Multi-agent system tự động nghiên cứu và viết bài học thuật bằng LangGraph",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── In-Memory Task Store ─────────────────────────────────────────────────────
# task_id → TaskRecord
tasks: dict[str, dict] = {}

NODE_ORDER = ["planner", "researcher", "writer", "reviewer"]
NODE_LABELS = {
    "planner":    "🗺️  Planner",
    "researcher": "🔍 Researcher",
    "writer":     "✍️  Writer",
    "reviewer":   "🔬 Reviewer",
}


# ─── Pydantic Models ──────────────────────────────────────────────────────────
class ResearchRequest(BaseModel):
    topic: str
    thread_id: Optional[str] = None


class TaskStatus(BaseModel):
    task_id: str
    status: str              # pending | running | completed | error
    topic: str
    current_node: Optional[str]
    completed_nodes: list[str]
    logs: list[dict]
    started_at: str
    finished_at: Optional[str]
    error: Optional[str]


# ─── Agent Runner (chạy trên thread riêng) ────────────────────────────────────
def _run_agent(task_id: str, topic: str) -> None:
    """Chạy toàn bộ LangGraph pipeline và cập nhật task store theo thời gian thực."""
    task = tasks[task_id]
    task["status"] = "running"

    def _log(node: str, message: str, level: str = "info"):
        """Helper ghi log vào task store."""
        entry = {
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "node": node,
            "level": level,
            "message": message,
        }
        task["logs"].append(entry)
        logger.info(f"[{task_id[:8]}] [{node}] {message}")

    try:
        _log("system", f"Khởi tạo Graph cho chủ đề: {topic}")
        compiled_graph = build_graph(use_persistence=True)

        thread_id = task.get("thread_id") or str(uuid.uuid4())
        config = {
            "configurable": {"thread_id": thread_id},
            "recursion_limit": 25,
        }

        initial_state = {
            "messages": [HumanMessage(content=topic)],
            "plan": "",
            "research_findings": "",
            "final_report": "",
            "feedback": "",
            "steps_completed": 0,
            "revision_count": 0,
            "is_approved": False,
        }

        _log("system", "Graph đã sẵn sàng, bắt đầu thực thi...")

        # ── Stream từng node update ──────────────────────────────────────────
        # stream_mode="updates" → mỗi chunk = {node_name: state_updates}
        for chunk in compiled_graph.stream(initial_state, config=config, stream_mode="updates"):
            for node_name, state_updates in chunk.items():
                # Cập nhật node đang chạy
                task["current_node"] = node_name
                if node_name not in task["completed_nodes"]:
                    task["completed_nodes"].append(node_name)

                # Trích xuất message mới nhất từ node để log
                messages = state_updates.get("messages", [])
                if messages:
                    latest_msg = messages[-1]
                    content = getattr(latest_msg, "content", "")
                    # Cắt ngắn để log không quá dài
                    preview = content[:300] + "..." if len(content) > 300 else content
                    _log(node_name, preview)

                # Lưu final_report khi Writer hoàn thành
                if node_name == "writer":
                    report = state_updates.get("final_report", "")
                    if report:
                        task["final_report"] = report
                        _log(node_name, f"Bài viết: ~{len(report.split())} từ")

                # Lưu kết quả đánh giá từ Reviewer
                if node_name == "reviewer":
                    is_approved = state_updates.get("is_approved", False)
                    revision_count = state_updates.get("revision_count", 0)
                    verdict = "APPROVED ✅" if is_approved else f"REVISION #{revision_count} 🔄"
                    _log(node_name, f"Verdict: {verdict}", level="success" if is_approved else "warning")
                    task["is_approved"] = is_approved
                    task["revision_count"] = revision_count

        # ── Hoàn thành ───────────────────────────────────────────────────────
        task["status"] = "completed"
        task["current_node"] = None
        task["finished_at"] = datetime.now().isoformat()
        _log("system", "Quá trình nghiên cứu hoàn thành! 🎉", level="success")

    except Exception as e:
        task["status"] = "error"
        task["error"] = str(e)
        task["finished_at"] = datetime.now().isoformat()
        _log("system", f"Lỗi: {e}", level="error")
        logger.exception(f"Agent error for task {task_id}")


# ─── API Endpoints ────────────────────────────────────────────────────────────

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "service": "Academic Task Learning Agent",
        "active_tasks": sum(1 for t in tasks.values() if t["status"] == "running"),
        "total_tasks": len(tasks),
    }


@app.post("/api/research", status_code=202)
async def start_research(req: ResearchRequest):
    """
    Bắt đầu một research task mới.
    Trả về task_id ngay lập tức, agent chạy bất đồng bộ trên background thread.
    """
    if not req.topic.strip():
        raise HTTPException(status_code=400, detail="Chủ đề không được để trống.")

    task_id = str(uuid.uuid4())
    tasks[task_id] = {
        "task_id": task_id,
        "status": "pending",
        "topic": req.topic.strip(),
        "thread_id": req.thread_id,
        "current_node": None,
        "completed_nodes": [],
        "logs": [],
        "final_report": "",
        "is_approved": False,
        "revision_count": 0,
        "error": None,
        "started_at": datetime.now().isoformat(),
        "finished_at": None,
    }

    # Chạy agent trên daemon thread (không block API)
    thread = threading.Thread(
        target=_run_agent,
        args=(task_id, req.topic.strip()),
        daemon=True,
        name=f"agent-{task_id[:8]}",
    )
    thread.start()

    logger.info(f"Task {task_id[:8]} started for topic: {req.topic[:60]}")
    return {"task_id": task_id, "status": "pending", "message": "Đã bắt đầu nghiên cứu."}


@app.get("/api/research/{task_id}")
async def get_task_status(task_id: str):
    """
    Lấy trạng thái hiện tại của task: status, node đang chạy, và toàn bộ logs.
    Client nên poll endpoint này mỗi 1-2 giây khi status = 'running'.
    """
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy task: {task_id}")

    task = tasks[task_id]
    return {
        "task_id": task_id,
        "status": task["status"],
        "topic": task["topic"],
        "current_node": task["current_node"],
        "completed_nodes": task["completed_nodes"],
        "logs": task["logs"],
        "is_approved": task.get("is_approved", False),
        "revision_count": task.get("revision_count", 0),
        "started_at": task["started_at"],
        "finished_at": task["finished_at"],
        "error": task["error"],
    }


@app.get("/api/research/{task_id}/result")
async def get_task_result(task_id: str):
    """
    Lấy bài viết học thuật hoàn chỉnh.
    Chỉ có giá trị khi status = 'completed'.
    """
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy task: {task_id}")

    task = tasks[task_id]
    if task["status"] == "running":
        raise HTTPException(status_code=202, detail="Agent đang xử lý, vui lòng thử lại sau.")
    if task["status"] == "error":
        raise HTTPException(status_code=500, detail=f"Task thất bại: {task['error']}")

    return {
        "task_id": task_id,
        "topic": task["topic"],
        "final_report": task["final_report"],
        "is_approved": task["is_approved"],
        "revision_count": task["revision_count"],
        "word_count": len(task["final_report"].split()),
        "started_at": task["started_at"],
        "finished_at": task["finished_at"],
    }


@app.delete("/api/research/{task_id}")
async def delete_task(task_id: str):
    """Xóa task khỏi bộ nhớ (không thể dừng task đang chạy)."""
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy task: {task_id}")
    task = tasks.pop(task_id)
    return {"message": f"Đã xóa task: {task['topic'][:50]}"}


@app.get("/api/tasks")
async def list_tasks():
    """Liệt kê tất cả tasks trong session hiện tại."""
    return [
        {
            "task_id": t["task_id"],
            "status": t["status"],
            "topic": t["topic"][:60],
            "started_at": t["started_at"],
        }
        for t in tasks.values()
    ]


# ─── Entry Point ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api.server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
