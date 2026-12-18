from contextlib import asynccontextmanager
from importlib.util import find_spec
import os
from typing import Annotated
from fastapi import FastAPI, APIRouter, Depends, BackgroundTasks, Request, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from app import database as d, services as svc, knowledge, security
from app.config import MODE
from app.schemas import Login, Complaint, Start, Review, CaseId, InvestigationResult
from app.runtime import RuntimeFactory
from app.agents import Pipeline


@asynccontextmanager
async def lifespan(app):
    d.initialize()
    svc.recover()
    yield


app = FastAPI(
    title="FinTrust Bank | Investigation API",
    version="1.0",
    description="Fictional training cases only. Login, then use Authorize with the returned bearer token. Analyst decisions concern routing only.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
api = APIRouter(prefix="/api/v1")
bearer = HTTPBearer(auto_error=False)
limiter = security.Limiter()


def error(request, status, message):
    return JSONResponse({"error": message, "correlation_id": request.state.cid}, status_code=status)


@app.middleware("http")
async def guard(request: Request, call_next):
    request.state.cid = d.uid("REQ")
    login = request.url.path.endswith("/auth/login")
    key = request.client.host if request.client else "local"
    if not limiter.allow(key + str(login), 15 if login else 600):
        return error(request, 429, "Rate limit exceeded")
    size = request.headers.get("content-length", "0")
    if (
        "transfer-encoding" in request.headers
        or not size.isdecimal()
        or len(size) > 6
        or int(size) > 16384
    ):
        return error(request, 413, "Request too large")
    try:
        response = await call_next(request)
    except Exception:
        return error(request, 500, "Internal service error")
    response.headers["X-Correlation-ID"] = request.state.cid
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(svc.Problem)
def problem(request, exc):
    if exc.status in (401, 403):
        with d.write() as db:
            d.audit(
                db,
                "access_denied",
                getattr(request.state, "actor", {"username": "anonymous", "role": "unknown"}),
                request.path_params.get("case_id"),
                status="denied",
                correlation=request.state.cid,
            )
    return error(request, exc.status, exc.message)


@app.exception_handler(RequestValidationError)
def invalid(request, exc):
    return error(
        request, 422, "Invalid input: " + ", ".join(str(e["loc"][0]) for e in exc.errors()[:3])
    )


@app.exception_handler(SQLAlchemyError)
def unavailable(request, exc):
    return error(request, 503, "Storage unavailable")


@app.exception_handler(LookupError)
def missing(request, exc):
    return error(request, 404, "Record unavailable")


def session():
    with d.Session(d.engine) as db:
        yield db


DB = Annotated[d.Session, Depends(session)]


def identity(request: Request, db: DB, auth=Depends(bearer)):
    try:
        user = db.get(d.User, security.decode(auth.credentials)) if auth else None
    except ValueError:
        user = None
    if not user:
        raise svc.Problem(401, "Authentication required")
    request.state.actor = user.public()
    return request.state.actor


Actor = Annotated[dict, Depends(identity)]


def staff(actor: Actor):
    if actor["role"] not in {"admin", "auditor", "analyst"}:
        raise svc.Problem(403, "Staff only")
    return actor


def analyst(actor: Actor):
    if actor["role"] != "analyst":
        raise svc.Problem(403, "Analyst required")
    return actor


Staff = Annotated[dict, Depends(staff)]
Analyst = Annotated[dict, Depends(analyst)]


def paginate(offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500)):
    return lambda stmt: stmt.offset(offset).limit(limit)


Page = Annotated[object, Depends(paginate)]


@app.get("/health")
def health():
    return dict(
        status="up",
        llm_mode=MODE,
        google_adk=bool(find_spec("google.adk")),
        vector_store="chroma" if find_spec("chromadb") else "unavailable",
    )


@app.get("/ready")
def ready(db: DB):
    db.execute(text("SELECT 1"))
    if not db.scalar(select(d.User.username)):
        raise svc.Problem(503, "Initialize demo users")
    if not find_spec("chromadb") or (
        MODE == "live"
        and not all(
            os.getenv(name) for name in ("GEMINI_MODEL", "GEMINI_API_KEY", "GEMINI_EMBEDDING_MODEL")
        )
    ):
        raise svc.Problem(503, "Configure Gemini and Chroma before live use")
    return health()


@api.post("/auth/login")
def login(body: Login, db: DB):
    user = db.get(d.User, body.username)
    if not user or not security.verify_password(body.password, user.password_hash):
        raise svc.Problem(401, "Invalid credentials")
    return {"access_token": security.issue(user.username), "token_type": "bearer"}


@api.get("/auth/me")
def me(actor: Actor):
    return actor


@api.post("/cases", status_code=201)
def submit(body: Complaint, actor: Actor, request: Request):
    """Submit an allegation. Trusted fields come exclusively from the synthetic ledger."""
    if actor["role"] != "customer":
        raise svc.Problem(403, "Customer only")
    with d.write() as db:
        fields = dict(
            **body.model_dump(), customer_id=actor["customer_id"], case_id=d.uid("BFS-FRD")
        )
        return d.create_case(db, fields, actor, request.state.cid)


Case = d.FraudDisputeCase
Run = d.InvestigationRun


@api.get("/cases")
def cases(actor: Actor, db: DB, page: Page):
    stmt = select(Case).order_by(Case.created.desc())
    if actor["role"] == "customer":
        stmt = stmt.filter_by(owner=actor["customer_id"])
    return [c.public() for c in db.scalars(page(stmt))]


@api.get("/cases/{case_id}")
def case(case_id: CaseId, actor: Actor, db: DB):
    obj = svc.require(db, Case, case_id)
    if actor["role"] == "customer" and obj.owner != actor["customer_id"]:
        raise svc.Problem(403, "Not your case")
    return obj.public()


@api.get("/cases/{case_id}/status")
def status(case_id: CaseId, actor: Actor, db: DB):
    return {"case_status": case(case_id, actor, db)["case_status"]}


@api.post("/cases/{case_id}/investigations", status_code=202)
def investigate(
    case_id: CaseId, body: Start, actor: Analyst, request: Request, tasks: BackgroundTasks
):
    """Start one actionable run. Poll the run until pending human review or failed."""
    if body.framework == "google_adk" and not find_spec("google.adk"):
        raise svc.Problem(503, "Google ADK is not installed")
    data, snapshot = svc.start(case_id, body.framework, actor, request.state.cid)
    tasks.add_task(svc.execute, data, snapshot)
    return {"run_id": data["run_id"], "status": "investigating", "llm_mode": MODE}


@api.get("/investigations")
def runs(actor: Staff, db: DB, page: Page):
    return [r.public() for r in db.scalars(page(select(Run).order_by(Run.id)))]


@api.get("/cases/{case_id}/investigations")
def history(case_id: CaseId, actor: Staff, db: DB, page: Page):
    svc.require(db, Case, case_id)
    return [r.public() for r in db.scalars(page(select(Run).filter_by(case_id=case_id)))]


@api.get("/investigations/{run_id}")
def run(run_id: str, actor: Staff, db: DB):
    return svc.require(db, Run, run_id).public()


@api.get("/investigations/{run_id}/result", response_model=InvestigationResult)
def report(run_id: str, actor: Staff, db: DB):
    result = RuntimeFactory.create(run(run_id, actor, db)).get_investigation_result()
    if not result:
        raise svc.Problem(409, "No validated report")
    return result


@api.get("/investigations/{run_id}/trace")
def trace(run_id: str, actor: Staff, db: DB):
    return RuntimeFactory.create(run(run_id, actor, db)).get_execution_trace()


@api.get("/reviews/pending")
def pending(actor: Analyst, db: DB, page: Page):
    return [
        c.public() for c in db.scalars(page(select(Case).filter_by(status="pending_human_review")))
    ]


@api.post("/cases/{case_id}/review")
def review(case_id: CaseId, body: Review, actor: Analyst, request: Request):
    """Approve or reject the proposed review route only; never a financial decision."""
    return svc.review(case_id, body, actor, request.state.cid)


@api.get("/cases/{case_id}/reviews")
def reviews(case_id: CaseId, actor: Staff, db: DB):
    svc.require(db, Case, case_id)
    return [r.data for r in db.scalars(select(d.AnalystReview).filter_by(case_id=case_id))]


@api.get("/cases/{case_id}/evidence")
def evidence(case_id: CaseId, actor: Staff, db: DB, request: Request):
    c = svc.require(db, Case, case_id)
    with d.write() as logdb:

        def log(action, **kw):
            d.audit(logdb, action, actor, case_id, correlation=request.state.cid, **kw)

        pipeline = Pipeline(d.snapshot(db, c.data), log)
        tools = pipeline.tools
        t = {"transaction_id": c.data["transaction_id"]}
        return [
            tools["get_transaction_details"](**t),
            tools["get_device_details"](**t),
            tools["get_authentication_evidence"](**t),
            tools["get_customer_confirmations"](case_id=case_id),
            tools["get_customer_dispute_history"](customer_id=c.owner),
        ]


@api.get("/audit/events")
def events(actor: Staff, db: DB, page: Page):
    return [e.data for e in db.scalars(page(select(d.AuditEvent).order_by(d.AuditEvent.sequence)))]


@api.get("/cases/{case_id}/audit")
def audit(case_id: CaseId, actor: Staff, db: DB, page: Page):
    svc.require(db, Case, case_id)
    stmt = select(d.AuditEvent).filter_by(case_id=case_id).order_by(d.AuditEvent.sequence)
    return [e.data for e in db.scalars(page(stmt))]


@api.post("/cases/{case_id}/compare")
def compare(case_id: CaseId, actor: Analyst, request: Request):
    """Run both engines on a frozen input. Comparison runs cannot be reviewed."""
    return svc.compare(case_id, actor, request.state.cid)


@api.get("/comparisons/{comparison_id}")
def comparison(comparison_id: str, actor: Staff, db: DB):
    return svc.require(db, d.Comparison, comparison_id).data


@api.get("/policies")
def policies(actor: Staff):
    return knowledge.documents()


app.include_router(api)
