import json
import asyncio
import os
import uuid
import logging
import sys
from pathlib import Path
from typing import AsyncGenerator
from fastapi import FastAPI, Request, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Add parent directory to sys.path to import academic_agent
current_dir = Path(__file__).parent
sys.path.append(str(current_dir.parent))

# Load environment variables
from dotenv import load_dotenv
load_dotenv(dotenv_path=current_dir.parent / ".env")

# Import LangGraph components
from academic_agent.graph import build_graph
from langchain_core.messages import HumanMessage

# Logging setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("web_demo")

app = FastAPI(title="Scholarly Atelier Web Demo")

# Build the graph
graph = build_graph(use_persistence=True)

@app.get("/", response_class=HTMLResponse)
async def get_index():
    index_path = current_dir / "index.html"
    with open(index_path, "r", encoding="utf-8") as f:
        return f.read()

@app.get("/stream")
async def stream_research(topic: str = Query(...)):
    """
    SSE endpoint that streams LangGraph updates to the client.
    """
    async def event_generator() -> AsyncGenerator[str, None]:
        thread_id = str(uuid.uuid4())
        config = {
            "configurable": {
                "thread_id": thread_id,
            },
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

        logger.info(f"🚀 Starting research on topic: {topic}")

        try:
            # We use astream to capture events from the graph
            async for event in graph.astream(initial_state, config=config, stream_mode="updates"):
                # event is a dict like {'planner': {...}} or {'researcher': {...}}
                for node_name, data in event.items():
                    logger.info(f"📍 Node completed: {node_name}")
                    
                    # Sanitize data for JSON serialization (convert messages to string)
                    sanitized_data = {}
                    for k, v in data.items():
                        if k == "messages":
                            # Convert list of BaseMessage to list of content
                            sanitized_data[k] = [
                                {"role": "ai" if "AI" in str(type(m)) else "human", "content": m.content}
                                if hasattr(m, "content") else str(m)
                                for m in v
                            ]
                        else:
                            sanitized_data[k] = v

                    # Prepare payload
                    payload = {
                        "node": node_name,
                        "data": sanitized_data,
                        "status": "completed"
                    }
                    
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    
                # Small sleep to allow visual updates in the UI
                await asyncio.sleep(0.5)

            # Signal completion
            yield f"data: {json.dumps({'status': 'end'})}\n\n"

        except Exception as e:
            logger.error(f"❌ Error in graph stream: {e}")
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
