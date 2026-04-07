# Academic Task Learning Agent

Multi-agent system dùng **LangGraph v0.2+** để tự động nghiên cứu và viết bài học thuật — từ một chủ đề bất kỳ đến bài hoàn chỉnh ~1500 từ, có tự phản biện và cải thiện.

---

## Kiến trúc

```
START → [Planner] → [Researcher] → [Writer] → [Reviewer] → END
                         ↑                          │
                         └──── feedback (nếu chưa đạt) ──┘
```

| Node | Vai trò |
|---|---|
| **Planner** | Phân tích yêu cầu, tạo lộ trình nghiên cứu + outline bài viết |
| **Researcher** | Gọi Tavily Search (4 queries), tổng hợp tài liệu thực tế từ Internet |
| **Writer** | Viết bài học thuật chuẩn: Abstract → Introduction → Body → Conclusion → References |
| **Reviewer** | Chấm điểm 4 tiêu chí (100đ). Đạt ≥75 → `END`. Chưa đạt → feedback quay về Researcher |

**Giới hạn vòng lặp:** Tối đa `MAX_REVISIONS = 3` lần chỉnh sửa để tránh vòng lặp vô tận.

---

## Cấu trúc thư mục

```
Tom4/
├── academic_agent/
│   ├── __init__.py
│   ├── state.py      # AgentState (TypedDict + add_messages reducer)
│   ├── nodes.py      # 4 nodes + Tavily @tool + routing function
│   ├── graph.py      # StateGraph builder (MemorySaver / SqliteSaver)
│   └── main.py       # Entry point (interactive + CLI mode)
├── outputs/          # Bài viết xuất ra (.md)
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## Cài đặt & Chạy

**1. Cài dependencies**
```bash
pip install -r requirements.txt
```

**2. Cấu hình API keys**
```bash
cp .env.example .env
# Mở .env và điền OPENAI_API_KEY, TAVILY_API_KEY
```

**3. Chạy**
```bash
# Interactive mode (chọn chủ đề từ menu)
python -m academic_agent.main

# Truyền chủ đề qua CLI
python -m academic_agent.main "Impact of LLMs on Scientific Research"
```

Bài viết hoàn chỉnh sẽ được lưu tại `outputs/` (định dạng Markdown).

---

## Tech Stack

- **LangGraph** `v0.2+` — Stateful graph, conditional edges, checkpointing
- **LangChain + GPT-4o** — LLM backbone cho tất cả các nodes
- **Tavily Search** — Real-time web search với `search_depth="advanced"`
- **MemorySaver / SqliteSaver** — Persistence giữa các bước (hỗ trợ resume)

---

## Biến môi trường

| Biến | Bắt buộc | Mô tả |
|---|---|---|
| `OPENAI_API_KEY` | ✅ | [platform.openai.com](https://platform.openai.com/api-keys) |
| `TAVILY_API_KEY` | ✅ | [app.tavily.com](https://app.tavily.com) — Free 1000 searches/tháng |
| `LANGCHAIN_API_KEY` | ❌ | LangSmith tracing (tùy chọn) |
