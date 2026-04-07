"""
graph.py - Xây dựng và biên dịch StateGraph cho Academic Task Learning Agent.

Kiến trúc luồng:
    START
      │
      ▼
  [planner] ──────────────────────────────────────────┐
      │                                                │
      ▼                                                │
  [researcher] ◄──────────────────────────────────────┤
      │                                                │
      ▼                                                │
  [writer]                                             │
      │                                                │
      ▼                                                │
  [reviewer]                                           │
      │                                                │
      ├── is_approved = True ──────────────► [END]     │
      │                                                │
      └── is_approved = False ─────────────────────────┘
              (Feedback → Researcher bổ sung dữ liệu)
"""

import logging
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from .state import AgentState
from .nodes import (
    planner_node,
    researcher_node,
    writer_node,
    reviewer_node,
    should_continue,
)

logger = logging.getLogger("academic_agent.graph")


def build_graph(use_persistence: bool = True) -> any:
    """
    Xây dựng và biên dịch StateGraph với đầy đủ nodes và edges.

    Args:
        use_persistence: Nếu True, dùng MemorySaver để lưu checkpoint giữa các lần chạy.
                         Có thể thay bằng SqliteSaver để persistence lâu dài.

    Returns:
        CompiledGraph sẵn sàng để invoke/stream.
    """
    logger.info("🏗️  Đang khởi tạo StateGraph...")

    # ── Khởi tạo graph với AgentState schema ──────────────────────────────────
    graph = StateGraph(AgentState)

    # ── Thêm các Nodes ────────────────────────────────────────────────────────
    graph.add_node("planner", planner_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("writer", writer_node)
    graph.add_node("reviewer", reviewer_node)

    logger.info("✓ Đã thêm 4 nodes: planner, researcher, writer, reviewer")

    # ── Định nghĩa các Edges (luồng chuyển tiếp) ──────────────────────────────

    # START → Planner: Luôn bắt đầu từ Planner
    graph.add_edge(START, "planner")

    # Planner → Researcher: Sau khi có Plan, tiến hành nghiên cứu
    graph.add_edge("planner", "researcher")

    # Researcher → Writer: Sau khi có dữ liệu, tiến hành viết bài
    graph.add_edge("researcher", "writer")

    # Writer → Reviewer: Sau khi viết xong, gửi cho Reviewer đánh giá
    graph.add_edge("writer", "reviewer")

    # Reviewer → (END hoặc Researcher): Conditional Edge
    # - should_continue() trả về "end"      → kết thúc
    # - should_continue() trả về "research" → quay lại Researcher
    graph.add_conditional_edges(
        "reviewer",
        should_continue,
        {
            "end": END,
            "research": "researcher",
        },
    )

    logger.info("✓ Đã kết nối tất cả edges (bao gồm conditional edge tại Reviewer)")

    # ── Biên dịch Graph với Checkpoint ────────────────────────────────────────
    if use_persistence:
        checkpointer = MemorySaver()
        compiled = graph.compile(checkpointer=checkpointer)
        logger.info("✓ Graph đã được biên dịch với MemorySaver (in-memory persistence)")
    else:
        compiled = graph.compile()
        logger.info("✓ Graph đã được biên dịch (không có persistence)")

    logger.info("🚀 Graph sẵn sàng hoạt động!")
    return compiled


def build_graph_with_sqlite(db_path: str = "academic_agent.db") -> any:
    """
    Biến thể dùng SqliteSaver để lưu trữ checkpoint persistent ra file DB.
    Hữu ích khi cần resume conversation sau khi restart chương trình.

    Args:
        db_path: Đường dẫn đến file SQLite.

    Returns:
        CompiledGraph với SqliteSaver checkpointer.
    """
    from langgraph.checkpoint.sqlite import SqliteSaver
    import sqlite3

    logger.info(f"🗄️  Khởi tạo SqliteSaver tại: {db_path}")

    graph = StateGraph(AgentState)

    graph.add_node("planner", planner_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("writer", writer_node)
    graph.add_node("reviewer", reviewer_node)

    graph.add_edge(START, "planner")
    graph.add_edge("planner", "researcher")
    graph.add_edge("researcher", "writer")
    graph.add_edge("writer", "reviewer")
    graph.add_conditional_edges(
        "reviewer",
        should_continue,
        {"end": END, "research": "researcher"},
    )

    conn = sqlite3.connect(db_path, check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    compiled = graph.compile(checkpointer=checkpointer)

    logger.info(f"✓ Graph với SQLite persistence tại '{db_path}' sẵn sàng!")
    return compiled
