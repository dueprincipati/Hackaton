"""
SSE streaming chat endpoint for follow-up Q&A about a contract.
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from config import get_settings
from models.contract import Contract, AnalysisStatus
from api.deps import get_db

router = APIRouter()


class ChatRequest(BaseModel):
    question: str


@router.post("/{contract_id}/chat")
async def chat(
    contract_id: str,
    body: ChatRequest,
    db: Session = Depends(get_db),
):
    contract = db.query(Contract).filter(Contract.id == contract_id).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found.")
    if contract.status != AnalysisStatus.DONE:
        raise HTTPException(status_code=409, detail="Analysis not complete yet.")

    return StreamingResponse(
        _stream_answer(contract_id, body.question),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _stream_answer(contract_id: str, question: str):
    from langchain_openai import ChatOpenAI
    from ingestion.vector_store import similarity_search
    from agent.prompts import SYSTEM_PROMPT

    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.vultr_model,
        openai_api_base=settings.vultr_inference_url,
        openai_api_key=settings.vultr_api_key,
        temperature=0.0,
        streaming=True,
    )

    # RAG: retrieve relevant contract chunks
    results = similarity_search(
        collection=settings.qdrant_contracts_collection,
        query=question,
        k=4,
        filter_={"must": [{"key": "contract_id", "match": {"value": contract_id}}]},
    )
    context = "\n\n---\n\n".join(r["text"] for r in results) if results else "No relevant context found."

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"The user has a question about the contract (ID: {contract_id}).\n\n"
                f"Relevant contract excerpts:\n\"\"\"\n{context[:3000]}\n\"\"\"\n\n"
                f"Question: {question}"
            ),
        },
    ]

    async for chunk in llm.astream(messages):
        token = chunk.content if hasattr(chunk, "content") else str(chunk)
        if token:
            yield f"data: {json.dumps({'token': token})}\n\n"
            await asyncio.sleep(0)   # yield control

    yield "data: [DONE]\n\n"
