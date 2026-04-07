"""
main.py - Entry point cho Academic Task Learning Agent.

Cách chạy:
    python -m academic_agent.main
    hoặc
    python academic_agent/main.py

Hỗ trợ 2 chế độ:
    1. Interactive mode: Nhập chủ đề trực tiếp từ terminal.
    2. Demo mode:        Chạy với chủ đề mẫu để kiểm tra hệ thống.
"""

import os
import sys
import uuid
import logging
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

# Load biến môi trường từ file .env
load_dotenv()

# Thêm thư mục gốc vào Python path để import package
sys.path.insert(0, str(Path(__file__).parent.parent))

from academic_agent.graph import build_graph

# ─── Logging Setup ────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s → %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("academic_agent.main")


# ─── Validation ───────────────────────────────────────────────────────────────
def validate_environment() -> bool:
    """Kiểm tra các biến môi trường bắt buộc trước khi chạy."""
    required_vars = {
        "OPENAI_API_KEY": "OpenAI API Key",
        "TAVILY_API_KEY": "Tavily Search API Key",
    }
    missing = []
    for var, name in required_vars.items():
        if not os.environ.get(var):
            missing.append(f"  ❌ {var} ({name})")

    if missing:
        print("\n⚠️  THIẾU BIẾN MÔI TRƯỜNG:")
        print("\n".join(missing))
        print("\n📝 Hướng dẫn: Sao chép file .env.example thành .env và điền API keys.")
        return False

    print("✅ Xác minh môi trường thành công!")
    return True


# ─── Runner ───────────────────────────────────────────────────────────────────
def run_agent(topic: str, use_sqlite: bool = False) -> str:
    """
    Chạy Academic Agent với chủ đề cho trước.

    Args:
        topic:      Chủ đề nghiên cứu mà người dùng muốn tìm hiểu.
        use_sqlite: Dùng SQLite persistence thay vì in-memory (MemorySaver).

    Returns:
        Bài viết học thuật hoàn chỉnh (final_report).
    """
    print("\n" + "═" * 70)
    print("   🎓 ACADEMIC TASK LEARNING AGENT - LangGraph v0.2+")
    print("═" * 70)
    print(f"📌 Chủ đề nghiên cứu: {topic}")
    print(f"⏰ Thời gian bắt đầu: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("═" * 70 + "\n")

    # Khởi tạo graph
    if use_sqlite:
        from academic_agent.graph import build_graph_with_sqlite
        app = build_graph_with_sqlite()
    else:
        app = build_graph(use_persistence=True)

    # Mỗi thread_id đại diện cho một phiên làm việc độc lập
    thread_id = str(uuid.uuid4())
    config = {
        "configurable": {
            "thread_id": thread_id,
        },
        "recursion_limit": 25,  # Giới hạn số lần đệ quy tối đa
    }

    # Khởi tạo state ban đầu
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

    logger.info(f"🚀 Bắt đầu graph với thread_id: {thread_id}")

    # ── Stream từng bước để theo dõi tiến trình ──────────────────────────────
    final_state = None
    step_count = 0

    try:
        for chunk in app.stream(initial_state, config=config, stream_mode="values"):
            step_count += 1
            steps_done = chunk.get("steps_completed", 0)

            # Hiển thị tin nhắn mới nhất nếu có
            messages = chunk.get("messages", [])
            if messages:
                latest_msg = messages[-1]
                if hasattr(latest_msg, "content") and latest_msg.content:
                    preview = latest_msg.content[:20000]
                    if len(latest_msg.content) > 20000:
                        preview += "..."
                    print(f"\n📢 {preview}")

            final_state = chunk

    except Exception as e:
        logger.error(f"❌ Lỗi trong quá trình chạy graph: {e}")
        raise

    # ── Xử lý kết quả cuối cùng ──────────────────────────────────────────────
    if not final_state:
        raise RuntimeError("Graph kết thúc mà không có state hợp lệ.")

    final_report = final_state.get("final_report", "")
    revision_count = final_state.get("revision_count", 0)
    total_steps = final_state.get("steps_completed", 0)
    is_approved = final_state.get("is_approved", False)

    print("\n" + "═" * 70)
    print("   📊 TỔNG KẾT QUÁ TRÌNH")
    print("═" * 70)
    print(f"✅ Trạng thái:     {'APPROVED' if is_approved else 'COMPLETED (max revisions)'}")
    print(f"🔄 Số lần chỉnh:   {revision_count}")
    print(f"📈 Tổng bước:      {total_steps}")
    print(f"📝 Độ dài bài:     {len(final_report.split())} từ | {len(final_report):,} ký tự")
    print(f"⏰ Hoàn thành lúc: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("═" * 70 + "\n")

    return final_report


# ─── Output Saver ─────────────────────────────────────────────────────────────
def save_report(report: str, topic: str) -> str:
    """Lưu bài viết ra file Markdown trong thư mục outputs/."""
    output_dir = Path("outputs")
    output_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_topic = "".join(c if c.isalnum() or c in " _-" else "_" for c in topic[:50])
    filename = output_dir / f"{timestamp}_{safe_topic}.md"

    with open(filename, "w", encoding="utf-8") as f:
        f.write(f"# {topic}\n\n")
        f.write(f"*Được tạo bởi Academic Task Learning Agent*\n")
        f.write(f"*Ngày: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n\n")
        f.write("---\n\n")
        f.write(report)

    logger.info(f"💾 Bài viết đã được lưu tại: {filename}")
    return str(filename)


# ─── Main Entry Point ─────────────────────────────────────────────────────────
def main():
    """Hàm main: kiểm tra môi trường và chạy agent."""

    # 1. Kiểm tra môi trường
    if not validate_environment():
        sys.exit(1)

    # 2. Lấy chủ đề từ command line args hoặc interactive input
    if len(sys.argv) > 1:
        # Nhận topic từ command line: python main.py "Tên chủ đề"
        topic = " ".join(sys.argv[1:])
        print(f"\n📌 Chủ đề từ command line: {topic}")
    else:
        # Demo topics mẫu
        demo_topics = [
            "The Impact of Large Language Models on Scientific Research and Academic Writing",
            "Quantum Computing Applications in Cryptography and Cybersecurity",
            "Climate Change Mitigation Strategies: A Comparative Analysis of Carbon Capture Technologies",
        ]

        print("\n🎯 ACADEMIC TASK LEARNING AGENT - Demo Mode")
        print("=" * 50)
        print("Chọn chủ đề demo hoặc nhập chủ đề của bạn:\n")
        for i, t in enumerate(demo_topics, 1):
            print(f"  [{i}] {t}")
        print(f"  [0] Nhập chủ đề tùy chỉnh")
        print()

        choice = input("Lựa chọn của bạn (0-3): ").strip()

        if choice == "0":
            topic = input("Nhập chủ đề nghiên cứu: ").strip()
            if not topic:
                print("❌ Chủ đề không được để trống!")
                sys.exit(1)
        elif choice in ["1", "2", "3"]:
            topic = demo_topics[int(choice) - 1]
        else:
            topic = demo_topics[0]
            print(f"ℹ️  Dùng chủ đề mặc định: {topic}")

    # 3. Chạy agent
    try:
        report = run_agent(topic)

        # 4. Hiển thị bài viết
        print("\n" + "═" * 70)
        print("   📄 BÀI VIẾT HỌC THUẬT HOÀN CHỈNH")
        print("═" * 70)
        print(report)
        print("═" * 70)

        # 5. Hỏi người dùng có muốn lưu không
        save_choice = input("\n💾 Lưu bài viết ra file Markdown? (y/n): ").strip().lower()
        if save_choice == "y":
            saved_path = save_report(report, topic)
            print(f"✅ Đã lưu tại: {saved_path}")

    except KeyboardInterrupt:
        print("\n\n⚠️  Người dùng đã hủy quá trình.")
        sys.exit(0)
    except Exception as e:
        logger.error(f"❌ Lỗi không mong muốn: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
