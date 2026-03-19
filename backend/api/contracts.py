"""
Contract upload, analysis trigger, and report retrieval endpoints.
"""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, BackgroundTasks
from sqlalchemy.orm import Session

from config import get_settings
from models.contract import Contract, Analysis, AnalysisStatus, ContractType
from models.report import ContractReport
from api.deps import get_db

router = APIRouter()

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


@router.post("/upload")
async def upload_contract(
    file: UploadFile = File(...),
    contract_type: str = Form(...),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: Session = Depends(get_db),
):
    settings = get_settings()

    # --- Input validation ---
    suffix = Path(file.filename).suffix.lower() if file.filename else ""
    if suffix not in settings.allowed_extensions:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported file type '{suffix}'. Allowed: {settings.allowed_extensions}",
        )

    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=422, detail="Invalid content type.")

    if contract_type not in ContractType.__members__.values():
        raise HTTPException(
            status_code=422,
            detail=f"Invalid contract_type. Must be one of: {list(ContractType)}",
        )

    # Read and size-check
    content = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File too large (max {settings.max_upload_size_mb} MB).",
        )

    # --- Save file ---
    contract_id = str(uuid.uuid4())
    dest_dir = Path(settings.upload_dir) / contract_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    # Sanitise filename: keep only alphanumeric, dash, underscore, dot
    safe_name = "".join(c for c in (file.filename or "contract") if c.isalnum() or c in "._-")
    dest_path = dest_dir / safe_name

    with open(dest_path, "wb") as f:
        f.write(content)

    # --- Persist to DB ---
    contract = Contract(
        id=contract_id,
        filename=safe_name,
        file_path=str(dest_path),
        contract_type=ContractType(contract_type),
        status=AnalysisStatus.PENDING,
    )
    db.add(contract)
    db.commit()

    return {"contract_id": contract_id, "status": "uploaded", "filename": safe_name}


@router.post("/{contract_id}/analyze")
async def analyze_contract(
    contract_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    contract = db.query(Contract).filter(Contract.id == contract_id).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found.")

    if contract.status == AnalysisStatus.PROCESSING:
        raise HTTPException(status_code=409, detail="Analysis already in progress.")

    contract.status = AnalysisStatus.PROCESSING
    db.commit()

    background_tasks.add_task(_run_analysis, contract_id, contract.file_path, contract.contract_type.value)

    return {"contract_id": contract_id, "status": "processing"}


@router.get("/{contract_id}/report")
def get_report(contract_id: str, db: Session = Depends(get_db)):
    contract = db.query(Contract).filter(Contract.id == contract_id).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found.")

    if contract.status == AnalysisStatus.PROCESSING:
        return {"contract_id": contract_id, "status": "processing"}

    if contract.status == AnalysisStatus.FAILED:
        analysis = db.query(Analysis).filter(Analysis.contract_id == contract_id).first()
        return {"contract_id": contract_id, "status": "failed", "error": analysis.error if analysis else None}

    analysis = db.query(Analysis).filter(Analysis.contract_id == contract_id).first()
    if not analysis or not analysis.report_json:
        raise HTTPException(status_code=404, detail="Report not yet available.")

    return {"contract_id": contract_id, "status": "done", "report": json.loads(analysis.report_json)}


@router.get("/")
def list_contracts(db: Session = Depends(get_db)):
    contracts = db.query(Contract).order_by(Contract.created_at.desc()).all()
    return [
        {
            "id": c.id,
            "filename": c.filename,
            "contract_type": c.contract_type,
            "status": c.status,
            "created_at": c.created_at.isoformat(),
        }
        for c in contracts
    ]


# ---- Background task ----

def _run_analysis(contract_id: str, file_path: str, contract_type: str):
    """Run the LangGraph agent in a background thread."""
    from sqlalchemy.orm import sessionmaker
    from models.contract import engine, Contract, Analysis, AnalysisStatus

    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()

    try:
        from agent.graph import contract_analysis_graph

        initial_state = {
            "contract_id": contract_id,
            "contract_type": contract_type,
            "contract_text": file_path,   # graph node_ingest expects file path here
            "clauses": [],
            "identified_clauses": [],
            "regulatory_refs": [],
            "missing_clauses": [],
            "report": None,
            "error": None,
        }

        result = contract_analysis_graph.invoke(initial_state)
        report: ContractReport = result["report"]

        analysis = db.query(Analysis).filter(Analysis.contract_id == contract_id).first()
        if not analysis:
            analysis = Analysis(contract_id=contract_id)
            db.add(analysis)

        analysis.overall_risk_score = report.overall_risk_score
        analysis.report_json = report.model_dump_json()

        contract = db.query(Contract).filter(Contract.id == contract_id).first()
        contract.status = AnalysisStatus.DONE
        db.commit()

    except Exception as exc:
        db.rollback()
        contract = db.query(Contract).filter(Contract.id == contract_id).first()
        if contract:
            contract.status = AnalysisStatus.FAILED
        analysis = db.query(Analysis).filter(Analysis.contract_id == contract_id).first()
        if not analysis:
            analysis = Analysis(contract_id=contract_id)
            db.add(analysis)
        analysis.error = str(exc)
        db.commit()
    finally:
        db.close()
