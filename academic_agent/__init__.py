"""
Academic Task Learning Agent
────────────────────────────
Multi-agent system sử dụng LangGraph để nghiên cứu và viết bài học thuật.

Kiến trúc: Planner → Researcher → Writer → Reviewer → (END | Researcher)
"""

from .state import AgentState
from .graph import build_graph, build_graph_with_sqlite

__version__ = "1.0.0"
__all__ = ["AgentState", "build_graph", "build_graph_with_sqlite"]
