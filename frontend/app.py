"""
ContractSense — Streamlit Frontend
"""
from __future__ import annotations

import json
import os
import time

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="ContractSense",
    page_icon="⚖️",
    layout="wide",
)

# ---- Sidebar ----
st.sidebar.title("⚖️ ContractSense")
st.sidebar.caption("AI-powered contract review for legal & compliance teams.")
st.sidebar.divider()
page = st.sidebar.radio("Navigate", ["Upload & Analyze", "Previous Contracts"])

# ---- Helpers ----

RISK_COLORS = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}
CONTRACT_TYPES = ["NDA", "ServiceAgreement", "EmploymentContract"]


def _poll_report(contract_id: str, max_attempts: int = 60) -> dict | None:
    for _ in range(max_attempts):
        resp = httpx.get(f"{API_URL}/api/contracts/{contract_id}/report", timeout=10)
        data = resp.json()
        if data.get("status") == "done":
            return data.get("report")
        if data.get("status") == "failed":
            st.error(f"Analysis failed: {data.get('error')}")
            return None
        time.sleep(3)
    st.error("Timeout: analysis took too long.")
    return None


def _render_report(report: dict):
    st.subheader("📋 Analysis Report")

    risk = report.get("overall_risk_score", 0)
    col1, col2, col3 = st.columns(3)
    col1.metric("Overall Risk Score", f"{risk:.0%}")
    col2.metric("Flagged Clauses", len(report.get("flagged_clauses", [])))
    col3.metric("Missing Clauses", len(report.get("missing_clauses", [])))

    st.info(f"**Summary:** {report.get('summary', '')}")

    # Recommendations
    if report.get("recommendations"):
        st.subheader("✅ Recommendations")
        for rec in report["recommendations"]:
            st.markdown(f"- {rec}")

    # Missing clauses
    if report.get("missing_clauses"):
        st.subheader("⚠️ Missing Mandatory Clauses")
        for mc in report["missing_clauses"]:
            st.markdown(f"- `{mc}`")

    # Flagged clauses table
    st.subheader("🔍 Flagged Clauses")
    for clause in report.get("flagged_clauses", []):
        risk_icon = RISK_COLORS.get(clause.get("risk_level", "LOW"), "")
        with st.expander(f"{risk_icon} [{clause['risk_level']}] {clause['clause_type']}"):
            st.markdown(f"**Original text:**\n> {clause.get('original_text', '')}")
            st.markdown(f"**Risk reasoning:** {clause.get('reasoning', '')}")
            st.markdown(f"**Suggestion:** {clause.get('suggestion', '')}")
            if clause.get("regulatory_refs"):
                st.markdown(f"**Regulatory references:** {', '.join(clause['regulatory_refs'])}")

    # Regulatory references
    if report.get("regulatory_references"):
        st.subheader("📚 Regulatory References")
        for ref in report["regulatory_references"]:
            st.markdown(
                f"- **{ref.get('regulation')} {ref.get('article')}** "
                f"(CELEX: `{ref.get('celex_number', 'N/A')}`): {ref.get('relevance', '')}"
            )


# ---- Pages ----

if page == "Upload & Analyze":
    st.title("Upload Contract for Analysis")

    with st.form("upload_form"):
        uploaded_file = st.file_uploader("Upload contract (PDF or DOCX)", type=["pdf", "docx"])
        contract_type = st.selectbox("Contract type", CONTRACT_TYPES)
        submitted = st.form_submit_button("Analyze")

    if submitted and uploaded_file:
        with st.spinner("Uploading contract..."):
            resp = httpx.post(
                f"{API_URL}/api/contracts/upload",
                files={"file": (uploaded_file.name, uploaded_file.read(), uploaded_file.type)},
                data={"contract_type": contract_type},
                timeout=30,
            )

        if resp.status_code != 200:
            st.error(f"Upload failed: {resp.text}")
            st.stop()

        contract_id = resp.json()["contract_id"]
        st.success(f"Uploaded! Contract ID: `{contract_id}`")

        # Trigger analysis
        resp2 = httpx.post(f"{API_URL}/api/contracts/{contract_id}/analyze", timeout=10)
        if resp2.status_code not in (200, 202):
            st.error(f"Failed to start analysis: {resp2.text}")
            st.stop()

        with st.spinner("Analyzing contract… this may take 1-2 minutes"):
            report = _poll_report(contract_id)

        if report:
            st.session_state["current_report"] = report
            st.session_state["current_contract_id"] = contract_id
            _render_report(report)

    # Chat panel
    if "current_report" in st.session_state:
        st.divider()
        st.subheader("💬 Ask a question about this contract")
        question = st.text_input("Your question", placeholder="Does this contract comply with GDPR?")
        if st.button("Ask") and question:
            contract_id = st.session_state["current_contract_id"]
            with st.spinner("Thinking..."):
                with httpx.Client(timeout=60) as client:
                    with client.stream(
                        "POST",
                        f"{API_URL}/api/contracts/{contract_id}/chat",
                        json={"question": question},
                    ) as stream:
                        answer_placeholder = st.empty()
                        answer = ""
                        for line in stream.iter_lines():
                            if line.startswith("data:"):
                                payload = line[5:].strip()
                                if payload == "[DONE]":
                                    break
                                try:
                                    token = json.loads(payload).get("token", "")
                                    answer += token
                                    answer_placeholder.markdown(answer)
                                except json.JSONDecodeError:
                                    pass


elif page == "Previous Contracts":
    st.title("Previous Contracts")
    resp = httpx.get(f"{API_URL}/api/contracts/", timeout=10)
    if resp.status_code != 200:
        st.error("Could not fetch contracts.")
        st.stop()

    contracts = resp.json()
    if not contracts:
        st.info("No contracts uploaded yet.")
    else:
        for c in contracts:
            status_icon = {"done": "✅", "processing": "⏳", "pending": "🕐", "failed": "❌"}.get(c["status"], "")
            with st.expander(f"{status_icon} {c['filename']} — {c['contract_type']} ({c['created_at'][:10]})"):
                st.write(f"**ID:** `{c['id']}`")
                st.write(f"**Status:** {c['status']}")
                if c["status"] == "done":
                    if st.button("Load Report", key=c["id"]):
                        resp2 = httpx.get(f"{API_URL}/api/contracts/{c['id']}/report", timeout=10)
                        _render_report(resp2.json().get("report", {}))
