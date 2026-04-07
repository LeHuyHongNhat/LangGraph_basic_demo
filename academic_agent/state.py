"""
state.py - Định nghĩa AgentState cho Academic Task Learning Agent.

Sử dụng TypedDict với Annotated để LangGraph quản lý state đúng cách.
- messages: Danh sách tin nhắn, tự động merge qua add_messages reducer.
- plan: Lộ trình nghiên cứu do Planner tạo ra.
- research_findings: Kết quả tìm kiếm từ Researcher.
- final_report: Bài viết học thuật cuối cùng từ Writer.
- feedback: Phản hồi từ Reviewer khi bài chưa đạt yêu cầu.
- steps_completed: Số bước đã hoàn thành (dùng cho logging).
- revision_count: Số lần đã chỉnh sửa (giới hạn vòng lặp vô tận).
- is_approved: Trạng thái phê duyệt từ Reviewer.
"""

from typing import List, Annotated
from typing_extensions import TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    # Danh sách toàn bộ tin nhắn trong cuộc hội thoại
    # add_messages là reducer: tự động append thay vì overwrite
    messages: Annotated[List[BaseMessage], add_messages]

    # Lộ trình nghiên cứu chi tiết do Planner tạo ra
    plan: str

    # Kết quả tổng hợp từ quá trình tìm kiếm Tavily
    research_findings: str

    # Bài viết học thuật hoàn chỉnh do Writer tổng hợp
    final_report: str

    # Phản hồi cụ thể từ Reviewer (chỉ có giá trị khi is_approved = False)
    feedback: str

    # Đếm số node đã được thực thi (dùng cho debug/logging)
    steps_completed: int

    # Số lần Reviewer gửi bài quay lại Researcher
    revision_count: int

    # True nếu Reviewer chấp thuận bài viết, False nếu cần chỉnh sửa
    is_approved: bool
