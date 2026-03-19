from __future__ import annotations
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class RiskLevel(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class ClauseType(str, Enum):
    PAYMENT = "payment"
    LIABILITY = "liability"
    TERMINATION = "termination"
    IP = "intellectual_property"
    CONFIDENTIALITY = "confidentiality"
    GOVERNING_LAW = "governing_law"
    DISPUTE_RESOLUTION = "dispute_resolution"
    INDEMNIFICATION = "indemnification"
    WARRANTY = "warranty"
    DATA_PROTECTION = "data_protection"
    NON_COMPETE = "non_compete"
    OTHER = "other"


class FlaggedClause(BaseModel):
    clause_type: ClauseType
    original_text: str = Field(description="Verbatim excerpt from the contract")
    risk_level: RiskLevel
    reasoning: str = Field(description="Why this clause is risky")
    suggestion: str = Field(description="How to improve or renegotiate")
    regulatory_refs: list[str] = Field(
        default_factory=list,
        description="Relevant regulation names (e.g. GDPR Art. 28)",
    )


class RegulatoryRef(BaseModel):
    regulation: str = Field(description="e.g. GDPR, Directive 2011/7/EU")
    article: str = Field(description="e.g. Art. 17")
    celex_number: str = Field(default="", description="e.g. 32016R0679")
    relevance: str = Field(description="Why this regulation applies")


class ContractReport(BaseModel):
    contract_id: str
    contract_type: Literal["NDA", "ServiceAgreement", "EmploymentContract"]
    overall_risk_score: float = Field(ge=0.0, le=1.0, description="0 = no risk, 1 = max risk")
    flagged_clauses: list[FlaggedClause] = Field(default_factory=list)
    missing_clauses: list[str] = Field(
        default_factory=list,
        description="Mandatory clause types not found in this contract",
    )
    regulatory_references: list[RegulatoryRef] = Field(default_factory=list)
    summary: str = Field(description="Plain-language executive summary")
    recommendations: list[str] = Field(
        default_factory=list,
        description="Top-level action items for the legal team",
    )
