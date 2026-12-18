"""FinTrust portal. Run from the repository root with streamlit run ui/streamlit_app.py."""

from urllib.parse import quote

import numpy as np
import pandas as pd
import requests
import streamlit as st


BASE = "http://localhost:8000"
FRAMEWORKS = {"langgraph": "LangGraph", "google_adk": "Google ADK"}
PAGES = {
    "customer": ["My disputes"],
    "analyst": [
        "Case workspace",
        "Human review",
        "Compare frameworks",
        "Audit trail",
        "Evaluation",
    ],
    "auditor": ["Audit trail", "Evaluation"],
    "admin": ["Audit trail", "Evaluation"],
}

st.set_page_config(page_title="FinTrust Bank • Investigations", page_icon="🏦", layout="wide")

# Only static markup is rendered as HTML. API text stays in plain-text or JSON views.
st.markdown(
    """
<style>
.block-container {max-width:1200px; padding-top:3rem; padding-bottom:4rem}
header[data-testid="stHeader"] {background:transparent}
[data-testid="stSidebar"] {background:white; border-right:1px solid #dce5f2}
[data-testid="stForm"], [data-testid="stVerticalBlockBorderWrapper"][style*="border: 1px"],
[data-testid="stMetric"], [data-testid="stExpander"] {
    border-color:#dae4f3; border-radius:16px; background:white;
}
[data-testid="stForm"] {padding:1.6rem; box-shadow:0 8px 32px #16396608}
[data-testid="stMetric"] {padding:16px 20px; border:1px solid #dce6f4}
[data-testid="stMetricValue"] {color:#104db0; font-weight:700}
h1,h2,h3 {letter-spacing:-.035em}
button[kind] {border-radius:9px; font-weight:600}
div[data-baseweb="input"],div[data-baseweb="textarea"],div[data-baseweb="select"]>div {
    border:1px solid #d6e1f3; background:#f7faff; border-radius:9px
}
.brand {display:flex; align-items:center; gap:11px; font-weight:750;
    font-size:22px; color:#10366a; letter-spacing:-.8px}
.brand svg {width:42px; height:46px}
.eyebrow {color:#1658bf; font-weight:700; letter-spacing:.14em; font-size:11px}
.hero {position:relative; overflow:hidden; padding:clamp(26px,4vw,60px);
    border-radius:22px; color:white; background:
    repeating-radial-gradient(circle at 108% 115%, transparent 0 20px,#ffffff13 21px 22px),
    linear-gradient(125deg,#082858 8%,#104cb3 72%,#2173e9)}
.hero .eyebrow {color:#b8dbff}
.hero .headline {margin:24px 0; font-weight:720; line-height:1.09;
    font-size:clamp(34px,3.45vw,52px); letter-spacing:-.045em}
.hero .intro {max-width:390px; line-height:1.65; color:#e0ecff; font-size:17px}
.hero .foot {margin-top:46px; border-top:1px solid #ffffff40;
    padding-top:18px; font-size:14px; font-weight:600}
</style>
""",
    unsafe_allow_html=True,
)


def brand():
    st.markdown(
        """
    <div class="brand">
    <svg viewBox="0 0 44 48" aria-hidden="true">
      <path fill="#135bd5" d="M22 1L42 8V22Q42 37 22 47Q2 37 2 22V8Z"/>
      <path fill="white" d="M11 15L22 9L33 15V17H11ZM14 20H18V31H14ZM20 20H24V36H20ZM26 20H30V31H26Z"/>
    </svg>FinTrust Bank</div>
    """,
        unsafe_allow_html=True,
    )


def logout():
    st.session_state.clear()
    st.rerun()


def api(path, body=None, *, params=None, token=None):
    token = token or st.session_state.get("token")
    try:
        response = requests.request(
            "GET" if body is None else "POST",
            BASE + "/api/v1" + path,
            headers={"Authorization": f"Bearer {token}"} if token else {},
            json=body,
            params=params,
            timeout=(4, 300),
            allow_redirects=False,
        )
        if response.status_code == 401 and "token" in st.session_state:
            logout()
        if not 200 <= response.status_code < 300:
            st.error(
                {
                    401: "Sign-in failed. Check your username and password.",
                    403: "You don’t have access to this resource.",
                    404: "Record not found. Refresh and check your selection.",
                    409: "The record has changed. Refresh before continuing.",
                    422: "Check the required fields and try again.",
                }.get(response.status_code, f"Request unsuccessful (HTTP {response.status_code}).")
            )
            st.stop()
        return response.json() if response.content else None
    except (requests.RequestException, ValueError):
        st.error(
            "No valid response from the bank service. Refresh to check status before retrying."
        )
        st.stop()


def records(path):
    rows = []
    while True:
        page = api(path, params={"limit": 500, "offset": len(rows)})
        rows.extend(page)
        if len(page) < 500:
            return rows


def service():
    try:
        response = requests.get(BASE + "/health", timeout=3)
        response.raise_for_status()
        mode = response.json()["llm_mode"]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        st.warning("Service unavailable")
    else:
        st.caption("🟢  Service connected")
        st.text(f"LLM mode: {mode}")


def login():
    brand()
    st.write("")
    left, right = st.columns([1.35, 1], gap="large")
    with left:
        st.markdown(
            """
        <div class="hero">
          <div class="eyebrow">FINTRUST &nbsp; / &nbsp; SECURE PORTAL</div>
          <div class="headline">AI Investigation<br>&amp; Dispute Resolution</div>
          <div class="intro">Report a transaction, examine the evidence and track each decision in one place.</div>
          <div class="foot">AI-assisted investigation &nbsp; · &nbsp; Human review</div>
        </div>
        """,
            unsafe_allow_html=True,
        )
    with right:
        with st.form("login", clear_on_submit=True):
            st.subheader("Welcome back")
            st.caption("Sign in with your FinTrust credentials.")
            username = st.text_input("Username", autocomplete="username")
            password = st.text_input("Password", type="password", autocomplete="current-password")
            if st.form_submit_button("Sign in", type="primary", width="stretch"):
                if not username.strip() or not password:
                    st.warning("Enter both credentials.")
                else:
                    token = api(
                        "/auth/login", {"username": username.strip(), "password": password}
                    )["access_token"]
                    profile = api("/auth/me", token=token)
                    if profile["role"] in PAGES:
                        st.session_state.update(token=token, profile=profile)
                        st.rerun()
                    st.error("No portal access for this role.")
        service()


def metrics(items):
    for col, (label, value) in zip(st.columns(len(items)), items.items()):
        col.metric(label, value)


def case_path(case_id):
    return "/cases/" + quote(str(case_id), safe="")


def select_case(rows):
    if not rows:
        st.info("No cases to display.")
        st.stop()
    by_id = {row["case_id"]: row for row in rows}
    selected = st.selectbox(
        "Select case",
        list(by_id),
        format_func=lambda key: f"{key}   ·   {by_id[key].get('transaction_id', '')}",
    )
    case = by_id[selected]
    with st.container(border=True):
        st.caption("CASE STATUS")
        st.text(str(case.get("case_status", "—")).replace("_", " ").title())
        st.caption("CUSTOMER STATEMENT")
        st.text(case.get("complaint_text") or "No statement available")
    return case


def customer():
    with st.form("new_case", clear_on_submit=True):
        st.subheader("Report a transaction")
        a, b = st.columns(2)
        transaction = a.text_input("Transaction ID")
        allegation = b.selectbox(
            "Issue type",
            ["unauthorized", "duplicate", "suspicious", "unknown"],
            format_func=str.capitalize,
        )
        location = st.text_input("Your location at the time (optional)")
        complaint = st.text_area(
            "What happened?", help="Never include PINs, passwords or full card numbers."
        )
        if st.form_submit_button("Submit dispute", type="primary"):
            if not transaction.strip() or not complaint.strip():
                st.warning("Enter the transaction ID and describe the issue.")
            else:
                payload = dict(
                    transaction_id=transaction.strip(),
                    complaint_text=complaint.strip(),
                    allegation_type=allegation,
                )
                if location.strip():
                    payload["customer_reported_location"] = location.strip()
                api("/cases", payload)
                st.success("Dispute submitted. Check its status below.")
    st.subheader("Dispute history")
    select_case(records("/cases"))


def report(run):
    st.text(f"Run: {run['run_id']}\nStatus: {run['status']}  ·  Mode: {run.get('llm_mode', '—')}")
    metrics({"Elapsed (ms)": run.get("elapsed_ms"), "Tool calls": run.get("tool_count")})
    result = run.get("result")
    if not result:
        st.info("No report available for this run.")
        return
    for field in (
        "recommended_route",
        "review_priority",
        "human_review_required",
        "recommendation_rationale",
        "complaint_summary",
        "observed_indicators",
        "contradictions",
        "missing_evidence",
        "policy_citations",
        "evidence_ids",
    ):
        st.caption(field.replace("_", " ").upper())
        value = result.get(field)
        if isinstance(value, (list, dict)):
            st.json(value)
        else:
            st.text("—" if value is None else str(value))
    with st.expander("Full report"):
        st.json(result)


def workspace(review=False):
    rows = records("/reviews/pending" if review else "/cases")
    if not review and rows:
        counts = pd.Series([r["case_status"] for r in rows]).value_counts()
        metrics(
            {
                "Total cases": len(rows),
                "Awaiting review": counts.get("pending_human_review", 0),
                "Investigation failed": counts.get("investigation_failed", 0),
            }
        )
        status = st.selectbox(
            "Filter by status",
            ["All", *counts.index],
            format_func=lambda s: s.replace("_", " ").title(),
        )
        if status != "All":
            rows = [r for r in rows if r["case_status"] == status]
    case = select_case(rows)
    path = case_path(case["case_id"])
    run_id = case.get("current_run_id") or case.get("investigation_run_id") or case.get("run_id")
    if not review:
        framework = st.radio(
            "Investigation framework", list(FRAMEWORKS), format_func=FRAMEWORKS.get, horizontal=True
        )
        if st.button("Start investigation", type="primary"):
            with st.spinner("Starting investigation…"):
                run_id = api(path + "/investigations", {"framework": framework})["run_id"]
    if not run_id:
        st.info("No current investigation.")
        return
    run = api("/investigations/" + quote(str(run_id), safe=""))
    st.subheader("Investigation report")
    st.text(run["framework"])
    report(run)
    if run["status"] == "investigating":
        if st.button("Refresh progress"):
            st.rerun()
    if st.checkbox("Show case evidence", key=f"evidence-{case['case_id']}"):
        st.json(api(path + "/evidence"))
    if review and run.get("result"):
        with st.form(f"decision-{run_id}"):
            st.subheader("Review proposed routing")
            decision = st.radio("Decision", ["approve", "reject"], index=None, horizontal=True)
            rationale = st.text_area("Rationale (at least 10 characters)").strip()
            if st.form_submit_button("Record decision", type="primary"):
                if not decision or len(rationale) < 10:
                    st.warning("Select a decision and enter at least 10 characters.")
                else:
                    api(
                        path + "/review",
                        dict(investigation_run_id=run_id, decision=decision, rationale=rationale),
                    )
                    st.session_state.reviewed = True
                    st.rerun()


def compare():
    st.caption("Run LangGraph and Google ADK on the same case and compare their findings.")
    case = select_case(records("/cases"))
    if st.button("Run both frameworks", type="primary"):
        with st.spinner("Running both investigations…"):
            comparison = api(case_path(case["case_id"]) + "/compare", {})
            st.session_state.last_comparison = (case["case_id"], comparison)
    compared_id, comparison = st.session_state.get("last_comparison", (None, None))
    if comparison and compared_id == case["case_id"]:
        st.subheader("Agreement")
        agreement = comparison["agreement"]
        scores = {}
        for field, label in [
            ("recommended_route", "Routing"),
            ("review_priority", "Priority"),
            ("human_review_required", "Human review"),
        ]:
            match = agreement.get(field + "_agreement")
            scores[label] = "—" if match is None else ("Match" if match else "Differ")
        metrics(scores)
        with st.expander("Agreement details"):
            st.json(agreement)
        for col, run in zip(st.columns(2), comparison["runs"]):
            with col:
                st.subheader(FRAMEWORKS.get(run["framework"], "Other"))
                report(run)


def audit():
    case = select_case(records("/cases"))
    events = records(case_path(case["case_id"]) + "/audit")
    st.subheader(f"Audit events ({len(events)})")
    for i, event in enumerate(events, start=1):
        with st.container(border=True):
            st.caption(f"EVENT {i:03}")
            st.json(event)


def evaluation():
    runs = pd.DataFrame(records("/investigations"))
    cases = pd.DataFrame(records("/cases"))
    statuses = cases.get("case_status", pd.Series(dtype=str)).value_counts()
    metrics(
        {
            "Pending review": statuses.get("pending_human_review", 0),
            "Routing approved": statuses.get("routing_approved", 0),
            "Routing rejected": statuses.get("routing_rejected", 0),
            "Failed cases": statuses.get("investigation_failed", 0),
        }
    )
    if runs.empty:
        st.info("No investigations recorded.")
        return
    st.subheader("Framework performance")
    st.caption(
        "All recorded runs, including retries. Latency and tool metrics exclude missing values."
    )
    for field in ("elapsed_ms", "tool_count"):
        runs[field] = pd.to_numeric(runs.get(field), errors="coerce")
    runs["failed"] = runs.status.eq("investigation_failed")
    finished = runs[runs.status.ne("investigating")]
    valid = finished.result.dropna()
    metrics(
        {
            "Total investigations": len(runs),
            "Reports generated": len(valid),
            "Failed investigations": int(runs.failed.sum()),
        }
    )
    if len(finished):
        metrics(
            {
                "Structured validity": f"{len(valid)/len(finished):.1%}",
                "Average ms": round(finished.elapsed_ms.mean(), 1),
                "Median ms": round(finished.elapsed_ms.median(), 1),
            }
        )
    if len(valid):
        metrics(
            {
                "Reports with citations": f"{valid.map(lambda r:bool(r['policy_citations'])).mean():.1%}",
                "Human review required": f"{valid.map(lambda r:r['human_review_required'] is True).mean():.1%}",
            }
        )
    summary = runs.groupby("framework").agg(
        Runs=("run_id", "size"),
        Failures=("failed", "sum"),
        **{
            "Failure %": ("failed", lambda x: 100 * x.mean()),
            "Median ms": ("elapsed_ms", "median"),
            "P95 ms": (
                "elapsed_ms",
                lambda x: np.percentile(x.dropna(), 95) if x.notna().any() else np.nan,
            ),
            "Avg. tools": ("tool_count", "mean"),
        },
    )
    st.dataframe(summary.round(2), width="stretch")
    st.subheader("Run status by framework")
    st.bar_chart(pd.crosstab(runs.framework, runs.status))
    st.dataframe(
        runs[["run_id", "case_id", "framework", "status", "llm_mode", "elapsed_ms", "tool_count"]],
        hide_index=True,
        width="stretch",
    )


def main():
    if "token" not in st.session_state:
        login()
        return
    profile = st.session_state.profile
    with st.sidebar:
        brand()
        st.divider()
        page = st.radio("WORKSPACE", PAGES[profile["role"]])
        st.divider()
        service()
        st.divider()
        st.text(f"{profile['username']} · {profile['role'].title()}")
        st.button("Sign out", on_click=st.session_state.clear, width="stretch")
    st.markdown(
        '<div class="eyebrow">INVESTIGATION &amp; DISPUTE RESOLUTION</div>', unsafe_allow_html=True
    )
    title, refresh = st.columns([4, 1])
    title.title(page)
    refresh.button("Refresh", width="stretch")
    if st.session_state.pop("reviewed", False):
        st.success("Decision recorded.")
    {
        "My disputes": customer,
        "Case workspace": workspace,
        "Human review": lambda: workspace(True),
        "Compare frameworks": compare,
        "Audit trail": audit,
        "Evaluation": evaluation,
    }[page]()


main()
