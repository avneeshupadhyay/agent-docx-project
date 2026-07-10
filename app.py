"""app.py — FastAPI entrypoint."""
from __future__ import annotations
import logging, os

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

import agent
import docgen
from models import AgentRequest, AgentResponse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("agent.api")

app = FastAPI(title="Autonomous Document Agent", version="1.0.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/agent", response_model=AgentResponse)
def run_agent(payload: AgentRequest):
    request_text = payload.request
    logger.info("Received request: %s", request_text[:120])

    try:
        execution_plan = agent.plan(request_text)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Agent failed during planning: {e}")

    try:
        sections = agent.execute(request_text, execution_plan)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Agent failed during execution: {e}")

    reflection = agent.reflect(request_text, sections)
    revised = False
    if not reflection.is_complete and reflection.missing_points:
        sections = agent.revise(request_text, execution_plan, sections, reflection)
        revised = True

    try:
        path = docgen.build_document(execution_plan, sections, request_text)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Document generation failed: {e}")

    llm_backend = "gemini" if os.environ.get("GEMINI_API_KEY") else "offline-fallback"

    return AgentResponse(
        status="success",
        document_type=execution_plan.document_type,
        document_title=execution_plan.document_title,
        plan=execution_plan,
        reflection=reflection,
        revised=revised,
        download_path=f"/agent/download/{os.path.basename(path)}",
        message="Document generated successfully." + (" Self-check found and patched gaps." if revised else " Self-check found no gaps."),
        llm_backend=llm_backend,
    )


@app.get("/agent/download/{filename}")
def download(filename: str):
    safe_name = os.path.basename(filename)
    path = os.path.join(docgen.OUTPUT_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", filename=safe_name)