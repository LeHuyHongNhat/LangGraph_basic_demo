"""
nodes.py - Định nghĩa 4 Agent Nodes cho Academic Task Learning Agent.

Mỗi node là một hàm nhận AgentState và trả về dict chứa các trường cần cập nhật.
Luồng: Planner → Researcher → Writer → Reviewer → (END hoặc quay lại Researcher)
"""

import os
import logging
from typing import Any

from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langchain_community.tools.tavily_search import TavilySearchResults

from .state import AgentState

# ─── Logging Setup ────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s → %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("academic_agent")

# ─── Hằng số ──────────────────────────────────────────────────────────────────
MAX_REVISIONS = 3  # Số lần tối đa Reviewer có thể gửi bài quay lại


# ─── Tool Definition ──────────────────────────────────────────────────────────
@tool
def tavily_search(query: str) -> str:
    """
    Tìm kiếm thông tin học thuật trên Internet bằng Tavily Search API.

    Args:
        query: Câu truy vấn tìm kiếm.

    Returns:
        Chuỗi kết quả tìm kiếm đã được định dạng.
    """
    search_tool = TavilySearchResults(
        max_results=5,
        search_depth="advanced",
        include_answer=True,
        include_raw_content=False,
    )
    results = search_tool.invoke(query)

    if not results:
        return "Không tìm thấy kết quả phù hợp."

    formatted = []
    for i, result in enumerate(results, 1):
        title = result.get("title", "N/A")
        url = result.get("url", "N/A")
        content = result.get("content", "N/A")
        formatted.append(f"[{i}] **{title}**\nURL: {url}\nNội dung: {content}\n")

    return "\n".join(formatted)


# ─── LLM Factory ──────────────────────────────────────────────────────────────
def _get_llm(temperature: float = 0.3) -> ChatOpenAI:
    """Khởi tạo ChatOpenAI GPT-4o với cấu hình chuẩn."""
    return ChatOpenAI(
        model="gpt-4o",
        temperature=temperature,
        api_key=os.environ.get("OPENAI_API_KEY"),
    )


# ─── Node 1: PLANNER ──────────────────────────────────────────────────────────
def planner_node(state: AgentState) -> dict[str, Any]:
    """
    Planner Node: Nhận yêu cầu từ người dùng và tạo lộ trình nghiên cứu chi tiết.

    Input:  state["messages"][-1] - Yêu cầu cuối cùng của người dùng.
    Output: state["plan"]         - Lộ trình nghiên cứu có cấu trúc.
    """
    logger.info("=" * 60)
    logger.info("🗺️  [NODE: PLANNER] Bắt đầu lập kế hoạch nghiên cứu...")

    llm = _get_llm(temperature=0.2)

    user_request = state["messages"][-1].content if state["messages"] else ""
    logger.info(f"📥 Yêu cầu nhận được: {user_request[:100]}...")

    system_prompt = """Bạn là một Planner học thuật chuyên nghiệp.
Nhiệm vụ: Tạo một lộ trình nghiên cứu CHI TIẾT và CÓ CẤU TRÚC dựa trên yêu cầu.

Lộ trình PHẢI bao gồm:
1. **Tổng quan chủ đề**: Định nghĩa và phạm vi nghiên cứu.
2. **Các từ khóa tìm kiếm**: Liệt kê 5-7 query tiếng Anh tối ưu cho Tavily.
3. **Cấu trúc bài viết**: Outline chi tiết (Introduction, Body sections, Conclusion).
4. **Tiêu chí đánh giá**: Bài viết đạt khi nào (độ sâu, số nguồn, độ chính xác...).

Viết bằng tiếng Việt, rõ ràng, có đánh số."""

    response = llm.invoke([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Lập kế hoạch nghiên cứu cho: {user_request}"},
    ])

    plan = response.content
    logger.info(f"✅ [PLANNER] Hoàn thành lộ trình ({len(plan)} ký tự)")
    logger.info("=" * 60)

    return {
        "plan": plan,
        "steps_completed": state.get("steps_completed", 0) + 1,
        "messages": [AIMessage(content=f"📋 **Lộ trình nghiên cứu đã sẵn sàng:**\n\n{plan}")],
    }


# ─── Node 2: RESEARCHER ───────────────────────────────────────────────────────
def researcher_node(state: AgentState) -> dict[str, Any]:
    """
    Researcher Node: Dùng Tavily Search để thu thập dữ liệu dựa trên Plan.
    Nếu có feedback từ Reviewer, sẽ tìm kiếm thêm để bổ sung điểm yếu.

    Input:  state["plan"], state["feedback"] (nếu là lần chỉnh sửa)
    Output: state["research_findings"] - Tổng hợp kết quả tìm kiếm.
    """
    logger.info("=" * 60)
    logger.info("🔍 [NODE: RESEARCHER] Bắt đầu thu thập tài liệu...")

    llm = _get_llm(temperature=0.1)
    plan = state.get("plan", "")
    feedback = state.get("feedback", "")
    revision_count = state.get("revision_count", 0)
    existing_findings = state.get("research_findings", "")

    if feedback:
        logger.info(f"🔄 Lần chỉnh sửa #{revision_count} - Bổ sung theo feedback của Reviewer")

    # Dùng LLM để trích xuất các query tìm kiếm từ Plan
    query_extraction_prompt = f"""Dựa vào lộ trình nghiên cứu sau, hãy tạo ra ĐÚNG 4 query tìm kiếm tiếng Anh
để dùng cho Tavily Search. Mỗi query trên một dòng, KHÔNG đánh số.

Lộ trình: {plan}
{"Feedback cần bổ sung: " + feedback if feedback else ""}

Chỉ trả về các query, không thêm giải thích."""

    query_response = llm.invoke([{"role": "user", "content": query_extraction_prompt}])
    queries = [q.strip() for q in query_response.content.strip().split("\n") if q.strip()][:4]

    logger.info(f"🎯 Các query sẽ tìm kiếm: {queries}")

    # Thực thi tìm kiếm cho từng query
    all_findings = []
    if existing_findings and feedback:
        all_findings.append(f"=== KẾT QUẢ CŨ ===\n{existing_findings}\n")

    for i, query in enumerate(queries, 1):
        logger.info(f"   🔎 Query {i}/{len(queries)}: '{query}'")
        try:
            result = tavily_search.invoke({"query": query})
            all_findings.append(f"--- Kết quả cho '{query}' ---\n{result}")
            logger.info(f"   ✓ Query {i} hoàn thành")
        except Exception as e:
            logger.warning(f"   ⚠️  Query {i} thất bại: {e}")
            all_findings.append(f"--- Kết quả cho '{query}' ---\nLỗi: {e}")

    combined_findings = "\n\n".join(all_findings)
    logger.info(f"✅ [RESEARCHER] Hoàn thành ({len(combined_findings)} ký tự dữ liệu thu thập)")
    logger.info("=" * 60)

    return {
        "research_findings": combined_findings,
        "steps_completed": state.get("steps_completed", 0) + 1,
        "messages": [AIMessage(
            content=f"🔍 **Researcher** đã thu thập {len(queries)} nguồn tài liệu. "
                    f"Tổng {len(combined_findings):,} ký tự dữ liệu."
        )],
    }


# ─── Node 3: WRITER ───────────────────────────────────────────────────────────
def writer_node(state: AgentState) -> dict[str, Any]:
    """
    Writer Node: Tổng hợp Plan + Research Findings thành bài viết học thuật.

    Input:  state["plan"], state["research_findings"], state["feedback"]
    Output: state["final_report"] - Bài viết học thuật hoàn chỉnh.
    """
    logger.info("=" * 60)
    logger.info("✍️  [NODE: WRITER] Bắt đầu soạn thảo bài viết học thuật...")

    llm = _get_llm(temperature=0.4)
    plan = state.get("plan", "")
    findings = state.get("research_findings", "")
    feedback = state.get("feedback", "")
    user_topic = state["messages"][0].content if state.get("messages") else "Chủ đề không xác định"

    feedback_section = f"\n\n**YÊU CẦU CẢI THIỆN TỪ REVIEWER:**\n{feedback}" if feedback else ""

    system_prompt = """Bạn là một Academic Writer chuyên nghiệp với phong cách viết học thuật chuẩn mực.

Yêu cầu bài viết:
- Cấu trúc: Abstract → Introduction → Background → Main Analysis → Discussion → Conclusion → References.
- Văn phong: Học thuật, khách quan, có dẫn chứng từ nguồn tài liệu.
- Độ dài: Tối thiểu 1500 từ.
- Định dạng: Markdown với heading rõ ràng (##, ###).
- References: Liệt kê URL nguồn cuối bài."""

    user_prompt = f"""Viết bài nghiên cứu học thuật về chủ đề: **{user_topic}**

**LỘ TRÌNH NGHIÊN CỨU:**
{plan}

**TÀI LIỆU THU THẬP:**
{findings[:8000]}  

{feedback_section}

Hãy viết bài học thuật HOÀN CHỈNH theo đúng cấu trúc yêu cầu."""

    response = llm.invoke([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ])

    report = response.content
    word_count = len(report.split())
    logger.info(f"✅ [WRITER] Hoàn thành bài viết (~{word_count} từ, {len(report)} ký tự)")
    logger.info("=" * 60)

    return {
        "final_report": report,
        "steps_completed": state.get("steps_completed", 0) + 1,
        "messages": [AIMessage(
            content=f"✍️ **Writer** đã hoàn thành bài viết học thuật (~{word_count} từ)."
        )],
    }


# ─── Node 4: REVIEWER ─────────────────────────────────────────────────────────
def reviewer_node(state: AgentState) -> dict[str, Any]:
    """
    Reviewer Node: Đánh giá chất lượng bài viết theo tiêu chí học thuật.

    - Nếu đạt: is_approved = True → Graph sẽ routing đến END.
    - Nếu chưa đạt (và chưa vượt MAX_REVISIONS): is_approved = False → quay lại Researcher.
    - Nếu vượt MAX_REVISIONS: Buộc phê duyệt để tránh vòng lặp vô tận.

    Input:  state["final_report"], state["plan"]
    Output: state["is_approved"], state["feedback"]
    """
    logger.info("=" * 60)
    logger.info("🔬 [NODE: REVIEWER] Bắt đầu đánh giá bài viết...")

    llm = _get_llm(temperature=0.1)
    report = state.get("final_report", "")
    plan = state.get("plan", "")
    revision_count = state.get("revision_count", 0)

    # Giới hạn vòng lặp: nếu đã chỉnh sửa quá nhiều lần, buộc phê duyệt
    if revision_count >= MAX_REVISIONS:
        logger.warning(
            f"⚠️  [REVIEWER] Đã đạt giới hạn {MAX_REVISIONS} lần chỉnh sửa. "
            f"Buộc phê duyệt để kết thúc."
        )
        return {
            "is_approved": True,
            "feedback": "",
            "steps_completed": state.get("steps_completed", 0) + 1,
            "messages": [AIMessage(
                content=f"⚠️ **Reviewer**: Đã đạt giới hạn {MAX_REVISIONS} lần chỉnh sửa. "
                        f"Phê duyệt bài viết để hoàn thành."
            )],
        }

    system_prompt = """Bạn là một Peer Reviewer học thuật nghiêm ngặt.
Đánh giá bài viết theo các tiêu chí:
1. **Cấu trúc** (25đ): Có đủ Abstract, Introduction, Body, Conclusion, References không?
2. **Nội dung** (25đ): Thông tin có chính xác, sâu sắc, có dẫn chứng không?
3. **Tính học thuật** (25đ): Văn phong, trích dẫn, tính khách quan.
4. **Độ bao phủ** (25đ): Có theo đúng lộ trình nghiên cứu không?

Phân loại kết quả:
- APPROVED: Tổng điểm >= 75/100.
- REVISION_NEEDED: Tổng điểm < 75/100.

Trả về JSON với format:
{
  "verdict": "APPROVED" hoặc "REVISION_NEEDED",
  "total_score": <số điểm>,
  "strengths": ["điểm mạnh 1", "điểm mạnh 2"],
  "weaknesses": ["điểm yếu 1", "điểm yếu 2"],
  "specific_feedback": "Hướng dẫn cụ thể để cải thiện (nếu REVISION_NEEDED)"
}"""

    response = llm.invoke([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Đánh giá bài viết sau:\n\nLỘ TRÌNH:\n{plan[:500]}\n\nBÀI VIẾT:\n{report[:6000]}"},
    ])

    # Parse kết quả từ Reviewer
    import json
    import re

    review_text = response.content
    is_approved = False
    feedback = ""
    score = 0

    try:
        json_match = re.search(r'\{[\s\S]*\}', review_text)
        if json_match:
            review_data = json.loads(json_match.group())
            verdict = review_data.get("verdict", "REVISION_NEEDED")
            is_approved = (verdict == "APPROVED")
            score = review_data.get("total_score", 0)
            feedback = review_data.get("specific_feedback", "")
            strengths = review_data.get("strengths", [])
            weaknesses = review_data.get("weaknesses", [])

            logger.info(f"📊 [REVIEWER] Điểm: {score}/100 | Verdict: {verdict}")
            if strengths:
                logger.info(f"   👍 Điểm mạnh: {'; '.join(strengths[:2])}")
            if weaknesses:
                logger.info(f"   👎 Điểm yếu: {'; '.join(weaknesses[:2])}")
        else:
            # Fallback nếu không parse được JSON
            is_approved = "APPROVED" in review_text.upper()
            feedback = review_text
            logger.warning("⚠️  [REVIEWER] Không parse được JSON, dùng fallback text analysis")

    except json.JSONDecodeError:
        is_approved = "APPROVED" in review_text.upper()
        feedback = review_text
        logger.warning("⚠️  [REVIEWER] JSON decode error, dùng fallback")

    status_emoji = "✅ APPROVED" if is_approved else "🔄 REVISION NEEDED"
    logger.info(f"🏁 [REVIEWER] Kết quả: {status_emoji}")
    logger.info("=" * 60)

    new_revision_count = revision_count if is_approved else revision_count + 1

    review_message = (
        f"✅ **Reviewer APPROVED** bài viết (Điểm: {score}/100). Hoàn thành!"
        if is_approved else
        f"🔄 **Reviewer yêu cầu chỉnh sửa** lần {new_revision_count}/{MAX_REVISIONS} "
        f"(Điểm: {score}/100).\n\n**Feedback:** {feedback}"
    )

    return {
        "is_approved": is_approved,
        "feedback": feedback if not is_approved else "",
        "revision_count": new_revision_count,
        "steps_completed": state.get("steps_completed", 0) + 1,
        "messages": [AIMessage(content=review_message)],
    }


# ─── Routing Function ─────────────────────────────────────────────────────────
def should_continue(state: AgentState) -> str:
    """
    Hàm routing cho Conditional Edge sau Reviewer Node.
    
    Returns:
        "end"      → Chuyển đến END nếu bài được phê duyệt.
        "research" → Quay lại Researcher nếu cần chỉnh sửa.
    """
    if state.get("is_approved", False):
        logger.info("🎯 [ROUTING] Bài viết được phê duyệt → Kết thúc (END)")
        return "end"
    else:
        logger.info("🔁 [ROUTING] Bài viết cần chỉnh sửa → Quay lại Researcher")
        return "research"
