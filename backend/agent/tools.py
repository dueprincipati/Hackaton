"""
LangChain @tool functions (MCP-style) used by the LangGraph agent.
"""
from __future__ import annotations

import json
import asyncio

from langchain_core.tools import tool

from config import get_settings
from ingestion.vector_store import similarity_search


# ----- RAG Tools -----

@tool
def search_contract(query: str, contract_id: str, k: int = 5) -> str:
    """
    Search the uploaded contract for clauses or text relevant to a query.
    Returns the top-k matching excerpts with their metadata.
    """
    results = similarity_search(
        collection=get_settings().qdrant_contracts_collection,
        query=query,
        k=k,
        filter_={"must": [{"key": "contract_id", "match": {"value": contract_id}}]},
    )
    if not results:
        return "No relevant clauses found in the contract for this query."

    output = []
    for r in results:
        output.append(f"[Score: {r['score']:.3f}]\n{r['text']}")
    return "\n\n---\n\n".join(output)


@tool
def search_regulations(query: str, k: int = 5) -> str:
    """
    Search the EU regulations knowledge base for content relevant to a query.
    Returns the top-k matching regulation excerpts.
    """
    results = similarity_search(
        collection=get_settings().qdrant_regulations_collection,
        query=query,
        k=k,
    )
    if not results:
        return "No relevant regulation found for this query."

    output = []
    for r in results:
        name = r["metadata"].get("regulation_name", "Unknown regulation")
        celex = r["metadata"].get("celex", "")
        output.append(f"[{name} | CELEX: {celex}]\n{r['text']}")
    return "\n\n---\n\n".join(output)


@tool
def fetch_eurlex_article(celex: str) -> str:
    """
    Fetch the full text of a specific EU regulation or directive from EUR-Lex
    using its CELEX number (e.g. '32016R0679' for GDPR).
    Returns the first 5000 characters of the regulation text.
    """
    from regulations.eurlex_fetcher import fetch_article_by_celex

    try:
        doc = asyncio.get_event_loop().run_until_complete(fetch_article_by_celex(celex))
        return f"[CELEX: {celex}]\n{doc['text'][:5000]}"
    except Exception as e:
        return f"Failed to fetch CELEX {celex}: {e}"


# ----- Analysis Tools -----

@tool
def identify_clause_type(clause_text: str, contract_type: str, llm_client) -> str:
    """
    Classify a contract clause and assess its risk.
    Returns a JSON string with clause_type, risk_level, reasoning, suggestion, regulatory_refs.
    """
    from agent.prompts import CLASSIFY_CLAUSE_PROMPT

    prompt = CLASSIFY_CLAUSE_PROMPT.format(
        contract_type=contract_type,
        clause_text=clause_text[:2000],
    )
    response = llm_client.invoke(prompt)
    # Extract JSON from LLM response
    return _extract_json(response.content if hasattr(response, "content") else str(response))


@tool
def check_missing_clauses(found_clause_types: list[str], contract_type: str) -> str:
    """
    Compare found clause types against the mandatory checklist for the given contract type.
    Returns a JSON list of missing mandatory clause types.
    """
    MANDATORY: dict[str, list[str]] = {
        "NDA": ["confidentiality", "governing_law", "termination", "dispute_resolution"],
        "ServiceAgreement": [
            "payment", "liability", "termination", "governing_law",
            "dispute_resolution", "intellectual_property", "data_protection",
        ],
        "EmploymentContract": [
            "payment", "termination", "governing_law",
            "non_compete", "confidentiality", "data_protection",
        ],
    }

    required = MANDATORY.get(contract_type, [])
    found_set = set(found_clause_types)
    missing = [c for c in required if c not in found_set]
    return json.dumps(missing)


# ----- Helper -----

def _extract_json(text: str) -> str:
    """Extract the first JSON object or array from an LLM response string."""
    import re
    match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    if match:
        return match.group(1)
    return text


ALL_TOOLS = [
    search_contract,
    search_regulations,
    fetch_eurlex_article,
    identify_clause_type,
    check_missing_clauses,
]
