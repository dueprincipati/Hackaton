"""
LangGraph agent state definition.
"""
from __future__ import annotations

from typing import Annotated, TypedDict
import operator

from models.report import ClauseType, FlaggedClause, RegulatoryRef, ContractReport


class AgentState(TypedDict):
    # Input
    contract_id: str
    contract_type: str          # "NDA" | "ServiceAgreement" | "EmploymentContract"
    contract_text: str          # full parsed text

    # Intermediate
    clauses: list[dict]         # raw clause chunks from chunker
    identified_clauses: Annotated[list[FlaggedClause], operator.add]
    regulatory_refs: Annotated[list[RegulatoryRef], operator.add]

    # Output
    missing_clauses: list[str]
    report: ContractReport | None

    # Control
    error: str | None
