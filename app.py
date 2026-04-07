"""
app.py - Streamlit Frontend cho Academic Task Learning Agent.

Giao diện bao gồm:
  - Form nhập chủ đề nghiên cứu
  - Progress tracker trực quan 4 node (Planner → Researcher → Writer → Reviewer)
  - Live log stream cập nhật theo thời gian thực
  - Hiển thị bài viết học thuật với Markdown rendering
  - Nút download bài viết ra file .md

Chạy: streamlit run app.py
API:  python -m uvicorn api.server:app --reload (port 8000)
"""

import time
import requests
from datetime import datetime
from pathlib import Path

import streamlit as st

# ─── Cấu hình trang ───────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Academic Agent",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Constants ────────────────────────────────────────────────────────────────
API_BASE = "http://localhost:8000/api"
POLL_INTERVAL = 1.5  # giây

NODE_CONFIG = {
    "planner":    {"label": "Planner",    "icon": "🗺️",  "color": "#4A90D9"},
    "researcher": {"label": "Researcher", "icon": "🔍", "color": "#7B68EE"},
    "writer":     {"label": "Writer",     "icon": "✍️",  "color": "#50C878"},
    "reviewer":   {"label": "Reviewer",   "icon": "🔬", "color": "#FF8C42"},
}
NODE_ORDER = ["planner", "researcher", "writer", "reviewer"]

DEMO_TOPICS = [
    "The Impact of Large Language Models on Scientific Research",
    "Quantum Computing Applications in Cybersecurity",
    "AI in Education: Benefits and Ethical Challenges",
    "Climate Change and Renewable Energy Transition",
    "Blockchain Technology in Healthcare Data Management",
]

# ─── Custom CSS ───────────────────────────────────────────────────────────────
st.markdown("""
<style>
    /* Header */
    .main-header {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
        padding: 2rem 2.5rem;
        border-radius: 16px;
        margin-bottom: 1.5rem;
        color: white;
        box-shadow: 0 4px 20px rgba(0,0,0,0.3);
    }
    .main-header h1 { margin: 0; font-size: 2rem; font-weight: 700; }
    .main-header p  { margin: 0.5rem 0 0; opacity: 0.8; font-size: 1rem; }

    /* Node cards */
    .node-card {
        background: #1e1e2e;
        border: 2px solid #2d2d42;
        border-radius: 12px;
        padding: 1rem;
        text-align: center;
        transition: all 0.3s ease;
    }
    .node-card.active  { border-color: #4A90D9; box-shadow: 0 0 15px rgba(74,144,217,0.4); }
    .node-card.done    { border-color: #50C878; background: #1a2e1a; }
    .node-icon   { font-size: 2rem; margin-bottom: 0.3rem; }
    .node-label  { font-size: 0.85rem; font-weight: 600; color: #ccc; }
    .node-status { font-size: 0.75rem; margin-top: 0.2rem; }

    /* Log area */
    .log-container {
        background: #0d1117;
        border: 1px solid #30363d;
        border-radius: 8px;
        padding: 1rem;
        font-family: 'JetBrains Mono', 'Courier New', monospace;
        font-size: 0.82rem;
        max-height: 320px;
        overflow-y: auto;
    }
    .log-system   { color: #58a6ff; }
    .log-planner  { color: #79c0ff; }
    .log-researcher { color: #d2a8ff; }
    .log-writer   { color: #56d364; }
    .log-reviewer { color: #ffa657; }
    .log-error    { color: #ff7b72; font-weight: bold; }
    .log-success  { color: #3fb950; font-weight: bold; }

    /* Report */
    .report-container {
        background: #fafafa;
        border: 1px solid #e0e0e0;
        border-radius: 12px;
        padding: 2rem 2.5rem;
        color: #1a1a1a;
        line-height: 1.8;
    }

    /* Status badge */
    .badge {
        display: inline-block;
        padding: 0.2rem 0.7rem;
        border-radius: 20px;
        font-size: 0.78rem;
        font-weight: 600;
        margin-left: 0.5rem;
    }
    .badge-running   { background: #1a3a5c; color: #58a6ff; }
    .badge-completed { background: #1a3a1a; color: #3fb950; }
    .badge-error     { background: #3a1a1a; color: #ff7b72; }
    .badge-pending   { background: #2a2a2a; color: #8b949e; }

    /* Sidebar */
    [data-testid="stSidebar"] { background: #0d1117; }

    /* Divider */
    hr { border-color: #30363d; }
</style>
""", unsafe_allow_html=True)


# ─── Helper Functions ─────────────────────────────────────────────────────────
def api_start(topic: str) -> dict:
    """Gọi POST /api/research để bắt đầu task mới."""
    resp = requests.post(f"{API_BASE}/research", json={"topic": topic}, timeout=10)
    resp.raise_for_status()
    return resp.json()


def api_status(task_id: str) -> dict:
    """Gọi GET /api/research/{id} để lấy trạng thái."""
    resp = requests.get(f"{API_BASE}/research/{task_id}", timeout=10)
    resp.raise_for_status()
    return resp.json()


def api_result(task_id: str) -> dict:
    """Gọi GET /api/research/{id}/result để lấy bài viết."""
    resp = requests.get(f"{API_BASE}/research/{task_id}/result", timeout=10)
    resp.raise_for_status()
    return resp.json()


def api_health() -> bool:
    """Kiểm tra FastAPI server có đang chạy không."""
    try:
        resp = requests.get(f"{API_BASE}/health", timeout=3)
        return resp.status_code == 200
    except Exception:
        return False


def render_node_progress(completed_nodes: list, current_node: str | None, status: str):
    """Hiển thị 4 node cards với trạng thái động."""
    cols = st.columns(4)
    for i, node_id in enumerate(NODE_ORDER):
        cfg = NODE_CONFIG[node_id]
        is_active = (current_node == node_id)
        is_done = (node_id in completed_nodes and current_node != node_id)

        if is_active:
            card_class = "node-card active"
            status_html = f'<div class="node-status" style="color:#4A90D9">⚡ Đang chạy...</div>'
        elif is_done:
            card_class = "node-card done"
            status_html = f'<div class="node-status" style="color:#50C878">✓ Hoàn thành</div>'
        else:
            card_class = "node-card"
            status_html = f'<div class="node-status" style="color:#555">○ Chờ</div>'

        with cols[i]:
            st.markdown(f"""
            <div class="{card_class}">
                <div class="node-icon">{cfg["icon"]}</div>
                <div class="node-label">{cfg["label"]}</div>
                {status_html}
            </div>
            """, unsafe_allow_html=True)


def render_logs(logs: list):
    """Hiển thị logs theo màu sắc từng node."""
    if not logs:
        return

    log_lines = []
    for entry in logs[-40:]:  # hiển thị 40 log gần nhất
        ts = entry.get("timestamp", "")
        node = entry.get("node", "system")
        level = entry.get("level", "info")
        msg = entry.get("message", "").replace("<", "&lt;").replace(">", "&gt;")

        # Truncate dài
        if len(msg) > 200:
            msg = msg[:200] + "..."

        css_class = f"log-{level}" if level in ("error", "success") else f"log-{node}"
        icon = {"planner": "🗺️", "researcher": "🔍", "writer": "✍️",
                "reviewer": "🔬", "system": "⚙️"}.get(node, "•")

        log_lines.append(
            f'<span class="{css_class}">[{ts}] {icon} [{node.upper():10s}] {msg}</span>'
        )

    html = '<div class="log-container">' + "<br>".join(log_lines) + "</div>"
    st.markdown(html, unsafe_allow_html=True)


def render_status_badge(status: str) -> str:
    labels = {
        "pending": ("Chờ xử lý", "badge-pending"),
        "running": ("Đang chạy", "badge-running"),
        "completed": ("Hoàn thành", "badge-completed"),
        "error": ("Lỗi", "badge-error"),
    }
    label, css = labels.get(status, (status, "badge-pending"))
    return f'<span class="badge {css}">{label}</span>'


# ─── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## ⚙️ Cài đặt")
    st.markdown("---")

    # API Status
    server_ok = api_health()
    if server_ok:
        st.success("✅ FastAPI Server: Online")
    else:
        st.error("❌ FastAPI Server: Offline")
        st.code("python -m uvicorn api.server:app --reload", language="bash")

    st.markdown("---")
    st.markdown("### 📖 Về hệ thống")
    st.markdown("""
**Academic Task Learning Agent**

Multi-agent LangGraph pipeline:
- 🗺️ **Planner** — Lập lộ trình nghiên cứu
- 🔍 **Researcher** — Tìm kiếm Tavily
- ✍️ **Writer** — Viết bài học thuật
- 🔬 **Reviewer** — Đánh giá & phản hồi

**Tech stack:**
`LangGraph` · `GPT-4o` · `Tavily` · `FastAPI` · `Streamlit`
    """)

    st.markdown("---")
    api_url = st.text_input("API URL", value="http://localhost:8000", key="api_url")
    if api_url != "http://localhost:8000":
        API_BASE = f"{api_url}/api"

    if st.button("📋 Swagger UI", use_container_width=True):
        st.markdown(f"[Mở Swagger]({api_url}/docs)", unsafe_allow_html=True)


# ─── Main Content ─────────────────────────────────────────────────────────────
st.markdown("""
<div class="main-header">
    <h1>🎓 Academic Task Learning Agent</h1>
    <p>Tự động nghiên cứu và viết bài học thuật bằng Multi-Agent LangGraph · GPT-4o · Tavily</p>
</div>
""", unsafe_allow_html=True)

# ─── Session State Init ───────────────────────────────────────────────────────
if "task_id" not in st.session_state:
    st.session_state.task_id = None
if "final_report" not in st.session_state:
    st.session_state.final_report = None
if "topic" not in st.session_state:
    st.session_state.topic = ""

# ─── Input Form ───────────────────────────────────────────────────────────────
col_input, col_demo = st.columns([3, 1])

with col_input:
    topic_input = st.text_area(
        "📌 Nhập chủ đề nghiên cứu",
        value=st.session_state.topic,
        height=100,
        placeholder="Ví dụ: The Impact of Large Language Models on Scientific Research...",
        key="topic_input",
    )

with col_demo:
    st.markdown("**💡 Chủ đề gợi ý:**")
    for demo in DEMO_TOPICS[:3]:
        if st.button(f"↗ {demo[:40]}...", key=f"demo_{demo[:15]}", use_container_width=True):
            st.session_state.topic = demo
            st.rerun()

col_btn1, col_btn2, col_btn3 = st.columns([2, 1, 1])
with col_btn1:
    start_disabled = not server_ok or not topic_input.strip()
    start_btn = st.button(
        "🚀 Bắt đầu Nghiên cứu",
        type="primary",
        disabled=start_disabled,
        use_container_width=True,
    )
with col_btn2:
    clear_btn = st.button("🗑️ Xóa kết quả", use_container_width=True)
with col_btn3:
    if st.session_state.task_id:
        st.caption(f"Task ID: `{st.session_state.task_id[:8]}...`")

if clear_btn:
    st.session_state.task_id = None
    st.session_state.final_report = None
    st.session_state.topic = ""
    st.rerun()

if start_btn and topic_input.strip():
    if not server_ok:
        st.error("❌ FastAPI Server chưa chạy. Hãy khởi động server trước!")
    else:
        try:
            result = api_start(topic_input.strip())
            st.session_state.task_id = result["task_id"]
            st.session_state.final_report = None
            st.session_state.topic = topic_input.strip()
            st.rerun()
        except Exception as e:
            st.error(f"❌ Không thể kết nối API: {e}")

st.markdown("---")

# ─── Progress & Live Logs ─────────────────────────────────────────────────────
if st.session_state.task_id:
    task_id = st.session_state.task_id

    header_col, badge_col = st.columns([5, 1])
    with header_col:
        st.markdown(f"### 📊 Tiến trình — *{st.session_state.topic[:70]}*")

    # Placeholders để cập nhật live
    badge_placeholder    = st.empty()
    node_placeholder     = st.empty()
    st.markdown("#### 📋 Live Logs")
    log_placeholder      = st.empty()
    stats_placeholder    = st.empty()

    # ── Polling loop ──────────────────────────────────────────────────────────
    while True:
        try:
            data = api_status(task_id)
        except Exception as e:
            st.error(f"❌ Lỗi polling: {e}")
            break

        status     = data.get("status", "pending")
        cur_node   = data.get("current_node")
        done_nodes = data.get("completed_nodes", [])
        logs       = data.get("logs", [])
        revisions  = data.get("revision_count", 0)

        # Cập nhật badge
        with badge_placeholder:
            st.markdown(
                f"**Trạng thái:** {render_status_badge(status)} "
                f"&nbsp;|&nbsp; **Bước:** {len(done_nodes)}/4 "
                f"&nbsp;|&nbsp; **Chỉnh sửa:** {revisions}x",
                unsafe_allow_html=True,
            )

        # Cập nhật node cards
        with node_placeholder.container():
            render_node_progress(done_nodes, cur_node, status)

        # Cập nhật logs
        with log_placeholder.container():
            render_logs(logs)

        # Kết thúc polling khi done
        if status == "completed":
            with stats_placeholder:
                try:
                    result = api_result(task_id)
                    st.session_state.final_report = result["final_report"]
                    approved = result.get("is_approved", False)
                    wc = result.get("word_count", 0)
                    fin = result.get("finished_at", "")[:19].replace("T", " ")

                    col_a, col_b, col_c, col_d = st.columns(4)
                    col_a.metric("Trạng thái", "✅ APPROVED" if approved else "⚠️ Max revisions")
                    col_b.metric("Số từ", f"~{wc:,}")
                    col_c.metric("Lần chỉnh sửa", revisions)
                    col_d.metric("Hoàn thành lúc", fin)
                except Exception:
                    pass
            break

        elif status == "error":
            st.error(f"❌ Lỗi: {data.get('error', 'Unknown error')}")
            break

        time.sleep(POLL_INTERVAL)

    st.markdown("---")

    # ── Hiển thị bài viết ─────────────────────────────────────────────────────
    if st.session_state.final_report:
        report = st.session_state.final_report

        tab_preview, tab_raw = st.tabs(["📄 Xem trước (Markdown)", "📝 Văn bản thuần"])

        with tab_preview:
            st.markdown(
                f'<div class="report-container">{report}</div>',
                unsafe_allow_html=True,
            )

        with tab_raw:
            st.text_area("Nội dung thô", value=report, height=500, label_visibility="collapsed")

        # Download button
        st.markdown("---")
        dl_col1, dl_col2 = st.columns([1, 3])
        with dl_col1:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_topic = "".join(
                c if c.isalnum() or c in " _-" else "_"
                for c in st.session_state.topic[:40]
            ).strip()
            filename = f"{timestamp}_{safe_topic}.md"

            full_content = (
                f"# {st.session_state.topic}\n\n"
                f"*Generated by Academic Task Learning Agent*\n"
                f"*Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n\n---\n\n"
                + report
            )
            st.download_button(
                label="⬇️ Tải xuống (.md)",
                data=full_content.encode("utf-8"),
                file_name=filename,
                mime="text/markdown",
                type="primary",
                use_container_width=True,
            )
        with dl_col2:
            st.caption(f"📁 File: `{filename}` · {len(report.split()):,} từ · {len(report):,} ký tự")

# ─── Empty State ─────────────────────────────────────────────────────────────
else:
    st.markdown("""
    <div style="text-align:center; padding:3rem; color:#555;">
        <div style="font-size:4rem;">🎓</div>
        <h3 style="color:#888;">Nhập chủ đề và nhấn "Bắt đầu Nghiên cứu" để khởi chạy agent</h3>
        <p style="color:#666;">Hệ thống sẽ tự động Lập kế hoạch → Tìm kiếm → Viết bài → Phản biện</p>
    </div>
    """, unsafe_allow_html=True)
