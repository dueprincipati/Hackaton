"""
LangGraph StateGraph for multi-step contract analysis.

Flow:
  ingest → plan_analysis → extract_clauses → risk_analysis
         → regulation_check → gap_check → generate_report
"""
from __future__ import annotations

import json
from typing import Any

from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END

from config import get_settings
from agent.state import AgentState
from agent.prompts import (
    SYSTEM_PROMPT,
    CLASSIFY_CLAUSE_PROMPT,
    REGULATION_CHECK_PROMPT,
    REPORT_SUMMARY_PROMPT,
)
from agent.tools import search_regulations, check_missing_clauses
from ingestion.parser import parse_file
from ingestion.chunker import chunk_document
from ingestion.vector_store import upsert_chunks, similarity_search
from models.report import (
    ContractReport, FlaggedClause, RegulatoryRef,
    ClauseType, RiskLevel,
)


def _get_llm() -> ChatOpenAI:
    settings = get_settings()
    return ChatOpenAI(
        model=settings.vultr_model,
        openai_api_base=settings.vultr_inference_url,
        openai_api_key=settings.vultr_api_key,
        temperature=0.0,
    )


def _parse_llm_json(text: str) -> dict[str, Any]:
    import re
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    return {}


# ---- Node functions ----

def node_ingest(state: AgentState) -> dict:
    """Parse file and upsert chunks into Qdrant."""
    settings = get_settings()

    parsed = parse_file(state["contract_text"])   # contract_text holds file path at this stage
    chunks = chunk_document(parsed["text"], state["contract_id"])

    texts = [c.text for c in chunks]
    metadatas = [
        {
            "contract_id": state["contract_id"],
            "contract_type": state["contract_type"],
            "chunk_index": c.chunk_index,
            "source": c.source,
        }
        for c in chunks
    ]
    upsert_chunks(settings.qdrant_contracts_collection, texts, metadatas)

    return {
        "contract_text": parsed["text"],
        "clauses": [{"text": c.text, "index": c.chunk_index} for c in chunks],
    }


def node_extract_clauses(state: AgentState) -> dict:
    """Classify each clause and assess risk with the LLM."""
    llm = _get_llm()
    identified: list[FlaggedClause] = []

    for clause in state["clauses"]:
        text = clause["text"]
        if len(text.strip()) < 30:
            continue

        prompt = CLASSIFY_CLAUSE_PROMPT.format(
            contract_type=state["contract_type"],
            clause_text=text[:2000],
        )
        response = llm.invoke([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ])
        data = _parse_llm_json(response.content)
        if not data:
            continue

        try:
            clause_type = ClauseType(data.get("clause_type", "other"))
        except ValueError:
            clause_type = ClauseType.OTHER

        try:
            risk_level = RiskLevel(data.get("risk_level", "LOW"))
        except ValueError:
            risk_level = RiskLevel.LOW

        identified.append(FlaggedClause(
            clause_type=clause_type,
            original_text=text[:500],
            risk_level=risk_level,
            reasoning=data.get("reasoning", ""),
            suggestion=data.get("suggestion", ""),
            regulatory_refs=data.get("regulatory_refs", []),
        ))

    return {"identified_clauses": identified}


def node_regulation_check(state: AgentState) -> dict:
    """Cross-reference flagged HIGH/MEDIUM clauses against the regulations KB."""
    llm = _get_llm()
    additional_refs: list[RegulatoryRef] = []

    for clause in state["identified_clauses"]:
        if clause.risk_level == RiskLevel.LOW:
            continue

        reg_results = similarity_search(
            collection=get_settings().qdrant_regulations_collection,
            query=f"{clause.clause_type.value} {clause.original_text[:200]}",
            k=3,
        )
        if not reg_results:
            continue

        excerpts = "\n\n".join(r["text"] for r in reg_results)
        prompt = REGULATION_CHECK_PROMPT.format(
            clause_type=clause.clause_type.value,
            clause_text=clause.original_text[:1000],
            regulation_excerpts=excerpts[:3000],
        )
        response = llm.invoke([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ])
        data = _parse_llm_json(response.content)

        for ref in data.get("references", []):
            additional_refs.append(RegulatoryRef(
                regulation=ref.get("regulation", ""),
                article=ref.get("article", ""),
                celex_number=ref.get("celex_number", ""),
                relevance=ref.get("relevance", ""),
            ))

    return {"regulatory_refs": additional_refs}


def node_gap_check(state: AgentState) -> dict:
    """Detect mandatory clauses missing from the contract."""
    found_types = [c.clause_type.value for c in state["identified_clauses"]]
    missing_json = check_missing_clauses.invoke({
        "found_clause_types": found_types,
        "contract_type": state["contract_type"],
    })
    missing = json.loads(missing_json)
    return {"missing_clauses": missing}


def node_generate_report(state: AgentState) -> dict:
    """Assemble the final ContractReport."""
    llm = _get_llm()
    clauses = state["identified_clauses"]

    high = sum(1 for c in clauses if c.risk_level == RiskLevel.HIGH)
    medium = sum(1 for c in clauses if c.risk_level == RiskLevel.MEDIUM)
    low = sum(1 for c in clauses if c.risk_level == RiskLevel.LOW)
    total = len(clauses) or 1

    # Risk score: weighted average (HIGH=1.0, MEDIUM=0.5, LOW=0.1)
    risk_score = min(1.0, (high * 1.0 + medium * 0.5 + low * 0.1) / total)

    key_findings = "\n".join(
        f"- [{c.risk_level.value}] {c.clause_type.value}: {c.reasoning[:100]}"
        for c in clauses[:10]
    )

    prompt = REPORT_SUMMARY_PROMPT.format(
        contract_type=state["contract_type"],
        flagged_count=len(clauses),
        high_count=high,
        medium_count=medium,
        low_count=low,
        missing_clauses=", ".join(state.get("missing_clauses", [])) or "none",
        risk_score=risk_score,
        key_findings=key_findings,
    )
    response = llm.invoke([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ])
    data = _parse_llm_json(response.content)

    report = ContractReport(
        contract_id=state["contract_id"],
        contract_type=state["contract_type"],
        overall_risk_score=round(risk_score, 3),
        flagged_clauses=clauses,
        missing_clauses=state.get("missing_clauses", []),
        regulatory_references=state.get("regulatory_refs", []),
        summary=data.get("summary", "Analysis complete."),
        recommendations=data.get("recommendations", []),
    )

    return {"report": report}


# ---- Build graph ----

def build_graph() -> Any:
    graph = StateGraph(AgentState)

    graph.add_node("ingest", node_ingest)
    graph.add_node("extract_clauses", node_extract_clauses)
    graph.add_node("regulation_check", node_regulation_check)
    graph.add_node("gap_check", node_gap_check)
    graph.add_node("generate_report", node_generate_report)

    graph.set_entry_point("ingest")
    graph.add_edge("ingest", "extract_clauses")
    graph.add_edge("extract_clauses", "regulation_check")
    graph.add_edge("regulation_check", "gap_check")
    graph.add_edge("gap_check", "generate_report")
    graph.add_edge("generate_report", END)

    return graph.compile()


# Singleton compiled graph
contract_analysis_graph = build_graph()
