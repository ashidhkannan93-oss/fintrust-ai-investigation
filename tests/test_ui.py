"""Drive the real Streamlit portal against the seeded in-process API."""

from pathlib import Path

import pytest
import requests
from streamlit.testing.v1 import AppTest

from conftest import password


APP = Path(__file__).resolve().parents[1] / "ui" / "streamlit_app.py"
CASE = "BFS-FRD-1001"


def run(app):
    app.run()
    assert not app.exception
    assert not app.error


def click(app, label):
    (button,) = [b for b in app.button if b.label == label]
    button.click()
    run(app)


@pytest.fixture
def login(client, monkeypatch):
    # Intercept both requests.get (health) and requests.request (API).
    def local_request(self, method, url, **kwargs):
        assert url.startswith("http://localhost:8000/")
        kwargs.pop("timeout", None)
        return client.request(
            method,
            url.removeprefix("http://localhost:8000"),
            follow_redirects=kwargs.pop("allow_redirects", True),
            **kwargs,
        )

    monkeypatch.setattr(requests.Session, "request", local_request)

    def sign_in(role):
        app = AppTest.from_file(str(APP), default_timeout=60)
        run(app)
        assert any(t.value == "LLM mode: mock" for t in app.text)
        app.text_input[0].input(role)
        app.text_input[1].input(password)
        click(app, "Sign in")
        assert app.session_state.profile["role"] == role
        return app

    return sign_in


def test_customer_dispute(login):
    app = login("customer")
    assert app.sidebar.radio[0].options == ["My disputes"]
    statement = "I did not authorize this card transaction in Pune."
    app.text_input[0].input("TXN-98765")
    app.text_area[0].input(statement)
    click(app, "Submit dispute")
    assert "Dispute submitted" in app.success[0].value
    history = next(s for s in app.selectbox if s.label == "Select case")
    assert len(history.options) == 2
    (new_id,) = [label.split()[0] for label in history.options if not label.startswith(CASE)]
    history.select(new_id)
    run(app)
    assert statement in [t.value for t in app.text]
    click(app, "Sign out")
    assert "token" not in app.session_state
    assert app.button[0].label == "Sign in"


def navigate(app, page):
    app.sidebar.radio[0].set_value(page)
    run(app)
    assert app.title[0].value == page


def select_case(app):
    selector = next(s for s in app.selectbox if s.label == "Select case")
    selector.select(CASE)
    run(app)


def test_analyst_workflow(login):
    app = login("analyst")
    select_case(app)
    click(app, "Start investigation")
    assert any("pending_human_review" in t.value for t in app.text)
    assert any(e.label == "Full report" for e in app.expander)

    navigate(app, "Human review")
    assert app.selectbox[0].value == CASE
    app.main.radio[0].set_value("approve")
    app.text_area[0].input("The evidence supports this proposed routing.")
    click(app, "Record decision")
    assert app.success[0].value == "Decision recorded."

    navigate(app, "Audit trail")
    select_case(app)
    assert any("routing_approved" in str(event.value) for event in app.json)

    navigate(app, "Compare frameworks")
    select_case(app)
    click(app, "Run both frameworks")
    assert {"Agreement", "LangGraph", "Google ADK"} <= {h.value for h in app.subheader}
    assert sum(e.label == "Full report" for e in app.expander) == 2

    navigate(app, "Evaluation")
    metrics = {m.label: m.value for m in app.metric}
    assert metrics["Routing approved"] == "1"
    assert metrics["Reports generated"] == "3"
    assert app.dataframe[0].value["Runs"].to_dict() == {"langgraph": 2, "google_adk": 1}
