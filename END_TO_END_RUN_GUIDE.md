# FinTrust AI Investigation & Dispute Resolution Portal
## End-to-End Application Run Guide

This document provides complete, step-by-step instructions to set up, initialize, run, and verify the FinTrust Bank AI Investigation and Dispute Resolution Portal from end to end.

---

## Table of Contents

1. [Architecture & Overview](#1-architecture--overview)
2. [Prerequisites & Environment Setup](#2-prerequisites--environment-setup)
3. [Configuration (.env)](#3-configuration-env)
4. [Database Seeding & Knowledge Base Ingestion](#4-database-seeding--knowledge-base-ingestion)
5. [Starting Application Services](#5-starting-application-services)
   - [FastAPI Backend Service](#51-fastapi-backend-service)
   - [Streamlit Web Portal](#52-streamlit-web-portal)
6. [End-to-End Walkthrough & User Workflows](#6-end-to-end-walkthrough--user-workflows)
   - [Workflow 1: Customer Filing a Dispute](#workflow-1-customer-filing-a-dispute)
   - [Workflow 2: Analyst Investigation (LangGraph or Google ADK)](#workflow-2-analyst-investigation-langgraph-or-google-adk)
   - [Workflow 3: Human-in-the-Loop (HITL) Routing Review](#workflow-3-human-in-the-loop-hitl-routing-review)
   - [Workflow 4: Multi-Framework Parity Comparison](#workflow-4-multi-framework-parity-comparison)
   - [Workflow 5: Auditor & Cryptographic Audit Verification](#workflow-5-auditor--cryptographic-audit-verification)
7. [API Walkthrough via Swagger UI](#7-api-walkthrough-via-swagger-ui)
8. [CLI Tools & Utilities](#8-cli-tools--utilities)
   - [Automated Comparison Export](#81-automated-comparison-export)
   - [Cryptographic Audit Chain Verification](#82-cryptographic-audit-chain-verification)
   - [Offline FastMCP Stdio Server Demo](#83-offline-fastmcp-stdio-server-demo)
9. [Running Tests & Code Quality Checks](#9-running-tests--code-quality-checks)
10. [Troubleshooting & Error Codes Reference](#10-troubleshooting--error-codes-reference)

---

## 1. Architecture & Overview

FinTrust Bank is a fictional training and dispute investigation system that pairs automated evidence gathering with strict human oversight:
- **Backend**: FastAPI (`app/main.py`) providing REST endpoints, JWT authentication, RBAC, and rate limiting.
- **Orchestration**: Dual agent engines for dispute investigation:
  - **LangGraph** (`app/graph.py`): StateGraph workflow with checkpoints.
  - **Google ADK** (`app/adk.py`): Google Agent Development Kit runtime.
- **RAG / Knowledge Base**: Chroma vector database (`app/knowledge.py`) indexing banking policies (`data/policies/FT-POL-*.md`).
- **Database**: SQLite (`app/database.py`) with SQLAlchemy ORM and an append-only SHA-256 hash-chained audit log.
- **Frontend UI**: Streamlit web portal (`ui/streamlit_app.py`) providing role-based workspaces for Customers, Analysts, Auditors, and Admins.
- **Safety Boundary**: The AI evaluates evidence and suggests a review queue; **only an authenticated analyst can approve or reject routing**. AI cannot close cases, issue refunds, alter ledgers, or execute financial transactions.

---

## 2. Prerequisites & Environment Setup

### System Requirements
- **Operating System**: Linux (tested on Ubuntu 22.04+), macOS, or Windows (WSL / PowerShell).
- **Python Version**: **Python 3.12** is required.
- **Network**: Internet access is only needed during `pip install` (mock mode runs 100% locally with zero external API calls).

### Step 2.1: Clone and Navigate to Repository Root
```bash
cd /path/to/fintrust-ai-investigation
```

### Step 2.2: Create and Activate Virtual Environment
On Linux / macOS:
```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### Step 2.3: Install Dependencies
For development and full testing suite (recommended):
```bash
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pip check
```

For production runtime only:
```bash
python -m pip install -r requirements.txt
python -m pip check
```

---

## 3. Configuration (.env)

Default settings run entirely in **mock mode** using local deterministic embeddings and rule-based extraction, requiring no API keys.

If `.env` does not exist, copy `.env.example` (or create `.env`):
```bash
cp .env.example .env
```

### Key Environment Variables

| Variable | Default Value | Description |
| :--- | :--- | :--- |
| `LLM_MODE` | `mock` | Set to `mock` for local deterministic execution or `live` for Google Gemini. |
| `GEMINI_API_KEY` | *(empty)* | Required only if `LLM_MODE=live`. |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model name used in live mode. |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-2` | Embedding model used in live mode. |
| `DATABASE_URL` | `sqlite:///./data/fintrust.db` | Path to main application SQLite database. |
| `CHECKPOINT_PATH` | `./data/graph.db` | Path to LangGraph state checkpoint database. |
| `CHROMA_PERSIST_DIRECTORY` | `./data/chroma` | Directory for persistent Chroma vector store. |
| `JWT_SECRET_KEY` | *(auto-generated)* | 32+ char secret string for persistent JWT signing. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | JWT token validity window (1–1440 minutes). |

---

## 4. Database Seeding & Knowledge Base Ingestion

Before starting the web services, initialize the relational database and the vector store.

### Step 4.1: Seed Database with Synthetic Fixtures & User Accounts
Run the database seeder:
```bash
python -m scripts.seed_database
```
- The script initializes SQLite tables and imports synthetic records:
  - 10 pre-configured dispute cases (`BFS-FRD-1001` through `BFS-FRD-1010`)
  - Fixtures for customers, transactions, devices, authentication events, confirmations, and dispute history.
- **Setting User Passwords**:
  The script prompts interactively for passwords for the 4 default roles:
  1. `customer` (linked to `CUST-1024`)
  2. `analyst`
  3. `auditor`
  4. `admin`
  *Passphrases must be 12 to 256 characters in length.*

> **Tip for Local Testing / POSIX Demos**:
> On Linux/macOS, run with `--generate` to automatically generate random passwords:
> ```bash
> python -m scripts.seed_database --generate
> ```
> Generated credentials are saved to `data/local-demo.json` (chmod 0600, git-ignored).

### Step 4.2: Ingest Policy Corpus into Vector Store
Build the persistent policy index in Chroma:
```bash
python -m scripts.ingest_policies
```
This parses and indexes the 7 banking policies in `data/policies/`:
- `FT-POL-001`: Unauthorized Electronic Fund Transfers (Regulation E)
- `FT-POL-002`: Duplicate Processing & Technical Transaction Errors
- `FT-POL-003`: Merchant Misrepresentation & Defective Goods
- `FT-POL-004`: Subscription Cancellation & Recurring Payments
- `FT-POL-005`: Account Takeover & Credential Compromise
- `FT-POL-006`: Friendly Fraud & First-Party Abuse Detection
- `FT-POL-007`: Processing Timelines & Provisional Credit Workflows

---

## 5. Starting Application Services

The application consists of two services running simultaneously:
1. **FastAPI Backend Service** (Port 8000)
2. **Streamlit Portal UI** (Port 8501)

### 5.1: FastAPI Backend Service
In your first terminal (with virtual environment activated):
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Verify service readiness in your browser or with curl:
```bash
curl http://127.0.0.1:8000/ready
```
Expected response:
```json
{"status":"up","llm_mode":"mock","google_adk":true,"vector_store":"chroma"}
```

- **Interactive Swagger Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc Documentation**: [http://localhost:8000/redoc](http://localhost:8000/redoc)

### 5.2: Streamlit Web Portal
Open a **second terminal**, activate `.venv`, and run:
```bash
streamlit run ui/streamlit_app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

- **Web Portal URL**: [http://localhost:8501](http://localhost:8501)

---

## 6. End-to-End Walkthrough & User Workflows

Follow these sequential workflows to experience the full end-to-end lifecycle of a dispute case.

### Workflow 1: Customer Filing a Dispute
1. Navigate to **[http://localhost:8501](http://localhost:8501)**.
2. Under **Sign in**, enter:
   - **Username**: `customer`
   - **Password**: *(password chosen during seeding)*
3. Select the **My disputes** page in the sidebar navigation.
4. Review the seeded dispute `BFS-FRD-1001`.
5. Scroll to **Submit a new dispute**:
   - **Transaction ID**: `TXN-98765`
   - **Allegation type**: `unauthorized`
   - **Customer reported location**: `Bengaluru`
   - **Complaint statement**:
     > *"I noticed an online card payment of INR 45,000 which I did not authorize. I was in Bengaluru when the transaction occurred, but the transaction appears to be associated with Mumbai. I do not recognize the device used for the payment."*
6. Click **Submit dispute**.
7. Observe the newly generated dispute ID (e.g., `BFS-FRD-1011`) with status `intake`.
8. Click **Sign out** in the sidebar.

---

### Workflow 2: Analyst Investigation (LangGraph or Google ADK)
1. In the login screen, enter:
   - **Username**: `analyst`
   - **Password**: *(analyst password)*
2. In the sidebar, select **Case workspace**.
3. Under **Select case**, pick `BFS-FRD-1001` (or your newly filed case).
4. Inspect the **Trusted ledger facts** displayed:
   - Disputed amount: `INR 45,000.00`
   - Merchant: `ElectroMart Online`
   - Device used: `DEV-8821` (unrecognized)
   - Location: `Mumbai` (discrepancy with customer's `Bengaluru`)
   - 2FA authentication: `not_confirmed`
5. Under **Run investigation**, choose an orchestration framework:
   - **LangGraph** (StateGraph pipeline)
   - **Google ADK** (Agent Development Kit pipeline)
6. Click **Start investigation**.
7. Click **Refresh status** until the run status changes to:
   `pending_human_review`
8. Expand the generated **Investigation Report**:
   - **Allegation categories**: `unauthorized`
   - **Device Evaluation**: Flags unrecognized hardware.
   - **Geo Discrepancy**: Flags Mumbai vs. Bengaluru variance.
   - **Policy Citations**: Grounded quotes from `FT-POL-001` (Regulation E).
   - **Review Priority**: `HIGH`
   - **Proposed Route**: `Specialist Investigation Queue`

---

### Workflow 3: Human-in-the-Loop (HITL) Routing Review
1. Still logged in as `analyst`, select **Human review** in the sidebar.
2. Select the case awaiting decision (`BFS-FRD-1001`).
3. Verify that the AI cannot automatically finalize routing or make financial transfers.
4. Enter your routing decision:
   - **Decision**: Select **Approve proposed route** (or **Reject**).
   - **Rationale**:
     > *"Device recognition and authentication gaps require specialist review."*
     *(Must contain between 10 and 1,500 characters, with at least 5 alphanumeric characters).*
5. Click **Submit routing decision**.
6. Note the status transition:
   - Case status becomes `routing_approved` (or `routing_rejected`).
   - The decision is permanently recorded in the immutable audit log.
   - Attempting to submit another review for this run will return `409 Conflict`.

---

### Workflow 4: Multi-Framework Parity Comparison
1. In the analyst portal, select **Compare frameworks** from the sidebar.
2. Choose case `BFS-FRD-1001`.
3. Click **Run paired comparison**.
   - This executes both **LangGraph** and **Google ADK** on identical, frozen case inputs.
   - Comparison runs are strictly isolated and have no review authority over case disposition.
4. Review the comparison breakdown:
   - **Framework Agreement**: Verification that both engines converged on identical routing queue and priority.
   - **Performance Metrics**: Elapsed time (`elapsed_ms`), tool invocation count, LLM call count, and token usage.
5. Select **Evaluation** in the sidebar to view aggregate parity charts and metrics across all recorded runs.

---

### Workflow 5: Auditor & Cryptographic Audit Verification
1. Click **Sign out** and log in as `auditor` or `admin`.
2. In the sidebar, navigate to **Audit trail**.
3. View the chronological event log:
   - Case creation (`case_created`)
   - Tool executions (`tool_executed`)
   - Policy retrievals (`policy_retrieved`)
   - Investigation completion (`investigation_completed`)
   - Human routing decision (`route_reviewed`)
4. Verify that each entry contains:
   - Actor username and role
   - Action type
   - Previous SHA-256 hash (`prev_hash`)
   - Current SHA-256 hash (`hash`)
   - Server-generated Correlation ID (`REQ-...`)

---

## 7. API Walkthrough via Swagger UI

You can also execute the entire workflow headlessly via the REST API using Swagger at **[http://localhost:8000/docs](http://localhost:8000/docs)**.

### Step 7.1: Authenticate
1. Open `POST /api/v1/auth/login`.
2. Execute with:
   ```json
   {
     "username": "analyst",
     "password": "YOUR_ANALYST_PASSWORD"
   }
   ```
3. Copy the returned `access_token`.
4. Scroll to the top of Swagger, click **Authorize** (lock icon), paste the token into the field, and click **Authorize**.

### Step 7.2: Start Investigation
Call `POST /api/v1/cases/BFS-FRD-1001/investigations`:
```json
{
  "framework": "langgraph"
}
```
Response (HTTP 202):
```json
{
  "run_id": "RUN-XXXXXXXXXXXX",
  "status": "investigating",
  "llm_mode": "mock"
}
```

### Step 7.3: Poll Run Status
Call `GET /api/v1/investigations/{run_id}` using the `run_id` received above until `"status": "pending_human_review"`.

### Step 7.4: Retrieve Validated Report
Call `GET /api/v1/investigations/{run_id}/result` to view the structured evidence, policy quotations, and queue recommendation.

### Step 7.5: Submit Review
Call `POST /api/v1/cases/BFS-FRD-1001/review`:
```json
{
  "investigation_run_id": "RUN-XXXXXXXXXXXX",
  "decision": "approve",
  "rationale": "Device recognition and authentication gaps require specialist review."
}
```

---

## 8. CLI Tools & Utilities

### 8.1: Automated Comparison Export
Export a comparison between LangGraph and Google ADK to JSON, CSV, and Markdown reports:
```bash
python -m scripts.run_comparison --case-id BFS-FRD-1001
```
- Prompts for analyst password.
- Writes detailed comparison reports to the `reports/` folder:
  - `reports/comparison_<ID>.json`
  - `reports/comparison_<ID>.csv`
  - `reports/comparison_<ID>.md`

### 8.2: Cryptographic Audit Chain Verification
Validate the SHA-256 cryptographic integrity of the entire audit trail:
```bash
python -m scripts.verify_audit
```
Expected output:
```text
Audit chain verified
```
*(Exits with status code 1 if any record has been modified or tampered with).*

### 8.3: Offline FastMCP Stdio Server Demo
Run the synthetic read-only Model Context Protocol (FastMCP) adapter:
```bash
python -m app.mcp_demo
```
- Runs over `stdin`/`stdout` (no HTTP port).
- Exposes case-scoped evidence tools (`get_transaction_details`, `get_device_details`, `retrieve_banking_policy`) for `BFS-FRD-1001`.
- Can be tested via pytest:
  ```bash
  pytest tests/test_mcp.py -v
  ```

---

## 9. Running Tests & Code Quality Checks

To verify all system invariants, run the test suite:

### Run Full Test Suite (Mock Mode)
```bash
pytest -v --tb=short
```

### Run Tests with Coverage Enforcement
```bash
pytest --cov=app --cov-report=term-missing --cov-fail-under=80 -m "not live"
```

### Code Formatting & Linting
```bash
ruff check .
ruff format --check .
```

---

## 10. Troubleshooting & Error Codes Reference

| Status Code | Meaning | Cause & Resolution |
| :--- | :--- | :--- |
| **401 Unauthorized** | Token missing or invalid | Sign in again via `POST /api/v1/auth/login` or the portal login form. |
| **403 Forbidden** | Role or owner restriction | You tried to perform an action not allowed for your role (e.g., customer attempting analyst review). |
| **404 Not Found** | Record does not exist | Invalid `case_id` or `run_id`. Verify the identifier against `/api/v1/cases`. |
| **409 Conflict** | Invalid state transition | The run is not in `pending_human_review`, or a review decision has already been submitted for this run. |
| **413 Payload Too Large** | Request exceeds 16 KiB | Trim complaint or rationale body below 16,384 bytes. |
| **422 Unprocessable** | Validation error | Rationale must be 10–1,500 chars with at least 5 letters/digits. Check input schema. |
| **429 Rate Limited** | Request threshold exceeded | Default limits are 15 logins and 600 general requests per minute per IP. |
| **503 Unavailable** | Service dependencies not ready | Verify database seeding (`python -m scripts.seed_database`) and Chroma vector store (`python -m scripts.ingest_policies`). |

---

*FinTrust Bank is a fictional demonstration application designed for safe, auditable AI investigation workflows.*
