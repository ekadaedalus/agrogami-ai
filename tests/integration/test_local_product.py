from pathlib import Path
from uuid import uuid4
from datetime import timedelta
from decimal import Decimal
import asyncio
import json
import pytest
from fastapi.testclient import TestClient
from agrogami.api.app import create_app, Role
from agrogami.application import ApplicationService, EvaluationRun
from agrogami.config import Settings
from agrogami.storage import Store
from agrogami.schemas import Coverage, TransactionType, TransactionDirection
from agrogami.fixtures import APPLICANT, fixture_event, fixture_sources, coverage, T0
from agrogami.ui.api_client import APIClient, ClientError
from agrogami.ui.samples import sample_sms, SCENARIOS
from agrogami.ui.formatting import display, money, humanize
from agrogami.mcp.server import create_prism, Gateway
from agrogami.fairness.metrics import fairness_metrics


def sidebar_input(app, label):
    return next(field for field in app.sidebar.text_input if field.label == label)


def technical_payloads(app):
    """Audit details stay recoverable without being the first view of evidence."""
    expanders = [item for item in app.expander if item.label.startswith("Technical evidence")]
    assert expanders
    assert all(not item.proto.expanded for item in expanders)

    def objects(value):
        yield value
        if isinstance(value, dict):
            for child in value.values():
                yield from objects(child)
        elif isinstance(value, list):
            for child in value:
                yield from objects(child)

    return [value for item in expanders for payload in item.json
            for value in objects(json.loads(payload.value))]


@pytest.fixture
def service(tmp_path):
    store = Store("sqlite:///" + str(tmp_path / "product.db"))
    service = ApplicationService(store, tmp_path / "private")
    yield service
    store.engine.dispose()

def seed(service):
    event = fixture_event("product")
    service.store.save(fixture_sources([event])[0])
    service.store.save(event)
    return event

def test_end_to_end_http_client_correction_and_immutable_history(service):
    from scripts.smoke_test import run
    with TestClient(create_app(service, tokens={"test-review": Role.reviewer})) as transport:
        result = run(APIClient("http://testserver", "test-review", transport))
    assert result["status"] == "passed"

def test_docs_ready_and_private_candidate_authorization(service):
    with TestClient(create_app(service, tokens={"review": Role.reviewer})) as client:
        docs = client.get("/docs")
        assert docs.status_code == 200 and "<h1>Agrogami AI</h1>" in docs.text
        assert "Traceable underwriting from financial records traditional credit systems ignore" in docs.text
        assert "Research Prototype" not in docs.text
        assert "Canonical" in docs.text and "Prism" in docs.text
        assert client.get("/api/docs").status_code == 200
        assert client.get("/ready").json()["optional_models"]["trocr"] is False
        assert client.get(f"/api/v1/candidates/{uuid4()}").status_code == 403

@pytest.mark.parametrize("scenario", SCENARIOS)
def test_synthetic_sample_intake(service, scenario):
    job = service.sms_intake(applicant_id=APPLICANT, account_id=uuid4(),
        text=sample_sms(scenario), provider="SYNTHETIC-bKash-like")
    assert job.event_id is not None
    assert job.status == "NEEDS_REVIEW"

def test_ui_unknowns_are_not_zero():
    assert "Unavailable" in display(None)
    assert display(0) == "0"
    assert "coverage_missing" in display(None, ("coverage_missing",))
    assert money(None) == "Unavailable"
    assert money("0") == "Tk 0.00"
    assert money("9007199254740993.25") == "Tk 9,007,199,254,740,993.25"
    assert money("100.00", "USD") == "USD 100.00"

def test_synthetic_document_scope_preserved_and_filenames_not_accepted(service):
    import base64
    from io import BytesIO
    from PIL import Image
    from agrogami.schemas import Source
    buffer = BytesIO()
    Image.new("RGB", (80, 80), "white").save(buffer, "PNG")
    with TestClient(create_app(service)) as client:
        body = {"applicant_id": str(APPLICANT), "content_base64": base64.b64encode(buffer.getvalue()).decode(), "synthetic": True}
        response = client.post("/api/v1/intake/document", json=body)
        assert response.status_code == 201
        source = service.store.get(Source, response.json()["source_id"])
        assert source.synthetic
        assert client.post("/api/v1/intake/document", json=body | {"filename": "../../private.env"}).status_code == 422

def test_project_docs_escape_uploaded_html_and_deny_path_selection(tmp_path):
    from fastapi import FastAPI
    from agrogami.api.project_docs import router
    (tmp_path / "PRD.md").write_text('<script>alert("secret")</script>', encoding="utf-8")
    app = FastAPI(docs_url=None)
    app.include_router(router(tmp_path))
    with TestClient(app) as client:
        response = client.get("/docs?path=../../.env")
        assert "<script>" not in response.text
        assert "&lt;script&gt;" in response.text

def test_project_docs_serve_architecture_diagram_by_allowlisted_name_only():
    from fastapi import FastAPI
    from agrogami.api.project_docs import router
    app = FastAPI(docs_url=None)
    app.include_router(router(Path("docs").resolve()))
    with TestClient(app) as client:
        assert 'src="/docs/assets/architecture-diagram.svg?v=' in client.get("/docs").text
        image = client.get("/docs/assets/architecture-diagram.svg")
        assert image.headers["cache-control"] == "no-cache"
        assert image.status_code == 200 and image.headers["content-type"].startswith("image/svg+xml")
        assert image.headers["x-content-type-options"] == "nosniff"
        for name in ("architecture.md", "..%2F..%2F.env", "evidence%2Fmcp-invocations.md"):
            assert client.get(f"/docs/assets/{name}").status_code == 404

def test_ui_overview_and_invalid_identifier_no_traceback():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(Path("src/agrogami/ui/app.py").resolve(), default_timeout=10).run()
    assert not app.exception
    assert app.title[0].value == "Agrogami AI"
    settings = next(item for item in app.sidebar.expander if item.label == "Developer settings")
    assert not settings.proto.expanded
    assert {field.label for field in settings.text_input} == {"API URL", "Demo credential", "Applicant UUID"}
    sidebar_input(app, "Applicant UUID").set_value("invalid").run()
    assert not app.exception
    assert app.error

def test_client_error_does_not_echo_response_body(service):
    with TestClient(create_app(service)) as transport:
        client = APIClient("http://testserver", transport=transport)
        with pytest.raises(ClientError, match="Reviewer/admin"):
            client.candidate(uuid4())

def test_prism_minimized_ledger_and_no_mutation(service):
    event = seed(service)
    ledger = Gateway(service).ledger(APPLICANT)
    assert ledger["events"][0]["event_id"] == str(event.event_id)
    assert "counterparty" not in ledger["events"][0]
    assert "account_id" not in ledger["events"][0]
    assert service.store.events(APPLICANT) == [event]

def test_prism_requires_explicit_enablement_and_credentials(service):
    with pytest.raises(ValueError, match="disabled"):
        create_prism(service, Settings(_env_file=None, mcp_enabled=False))
    with pytest.raises(ValueError, match="credentials"):
        create_prism(service, Settings(_env_file=None, mcp_enabled=True, demo_tokens={}))

def test_prism_as_its_own_process_checks_credentials_and_reads(service, tmp_path):
    """No ready service is handed over here, exactly as in `python -m agrogami.mcp.server`."""
    seed(service)
    settings = Settings(_env_file=None, mcp_enabled=True, mcp_auth_token="view", demo_tokens={"admin-code": "admin"},
                        database_url="sqlite:///" + str(tmp_path / "product.db"), private_data_dir=tmp_path / "private")
    _, application = create_prism(settings=settings)
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "get_evidence_ledger", "arguments": {"applicant_id": str(APPLICANT)}}}
    with TestClient(application, base_url="http://127.0.0.1:8001") as client:
        accept = {"Accept": "application/json, text/event-stream"}
        assert client.post("/mcp", headers=accept, json=call).status_code == 401
        assert client.post("/mcp", headers=accept | {"Authorization": "Bearer wrong"}, json=call).status_code == 401
        for _ in range(2):  # a second request must work as well
            response = client.post("/mcp", headers=accept | {"Authorization": "Bearer admin-code"}, json=call)
            assert response.status_code == 200, response.text
            result = response.json()["result"]
            assert not result.get("isError") and json.loads(result["content"][0]["text"])["events"]


def test_sdk_diagnostics_do_not_log_untrusted_arguments(service, caplog):
    import logging
    create_prism(service, Settings(_env_file=None, mcp_enabled=True, mcp_auth_token="test-token"))
    with caplog.at_level(logging.WARNING):
        logging.getLogger("mcp.server.lowlevel.server").warning("Unknown tool raw-phone-01700000000 secret-token")
    assert "01700000000" not in caplog.text
    assert "secret-token" not in caplog.text
    assert "mcp_protocol" in caplog.text

@pytest.mark.parametrize("page", ["Overview", "Applicant Evidence", "Evidence Review", "Event Ledger", "Financial Profile",
    "Assessment", "Explanation", "Fairness & Evaluation", "Audit Trail", "Documentation"])
def test_ui_pages_use_backend_without_tracebacks(service, monkeypatch, page):
    from streamlit.testing.v1 import AppTest
    seed(service)
    snapshot = service.assessment(applicant_id=APPLICANT, t0=T0, coverage=coverage())
    original = APIClient.__init__
    with TestClient(create_app(service, tokens={"review": Role.reviewer})) as transport:
        def initialize(self, base_url, token="", **kwargs):
            original(self, base_url, token, transport)
        monkeypatch.setattr(APIClient, "__init__", initialize)
        app = AppTest.from_file(Path("src/agrogami/ui/app.py").resolve(), default_timeout=10)
        app.session_state["applicant"] = str(APPLICANT)
        app.session_state["assessment_id"] = str(snapshot.assessment_id)
        app.run()
        sidebar_input(app, "Demo credential").set_value("review")
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception
        assert not app.error

def test_ui_full_synthetic_review_assessment_workflow(service, monkeypatch):
    from streamlit.testing.v1 import AppTest
    original = APIClient.__init__
    with TestClient(create_app(service, tokens={"review": Role.reviewer})) as transport:
        def initialize(self, base_url, token="", **kwargs):
            original(self, base_url, token, transport)
        monkeypatch.setattr(APIClient, "__init__", initialize)
        app = AppTest.from_file(Path("src/agrogami/ui/app.py").resolve(), default_timeout=10).run()
        sidebar_input(app, "Demo credential").set_value("review")
        app.sidebar.radio[0].set_value("Applicant Evidence").run()
        app.button[0].click().run()
        assert not app.exception and app.session_state["job"]["candidate_id"]
        job = app.session_state["job"]
        assert job in technical_payloads(app)
        app.sidebar.radio[0].set_value("Evidence Review").run()
        assert not app.exception and not app.error
        payloads = technical_payloads(app)
        candidate = transport.get(f"/api/v1/candidates/{job['candidate_id']}",
                                  headers={"X-Agrogami-Token": "review"}).json()
        source = transport.get(f"/api/v1/sources/{job['source_id']}").json()
        events = transport.get(f"/api/v1/applicants/{source['applicant_id']}/events").json()
        assert candidate in payloads and source in payloads and events[0] in payloads
        assert candidate["fields"]["amount"]["location"]["span_start"] is not None
        assert candidate["fields"]["amount"]["location"]["span_end"] is not None
        assert len(source["source_hash"]) == 64
        assert "Ownership not confirmed" in "\n".join(item.value for item in app.markdown)
        app.button[0].click().run()  # nothing entered: refused, no correction appended
        assert not app.exception and app.error and len(transport.get(
            f"/api/v1/applicants/{source['applicant_id']}/events").json()) == len(events)
        app.text_area(key="review_changes").set_value('{"ownership": "external"}')
        app.text_input(key="review_reason").set_value("Synthetic ownership corroborated")
        app.button[0].click().run()
        assert not app.exception and not app.error
        app.sidebar.radio[0].set_value("Financial Profile").run()
        assert not app.exception and len(app.dataframe) == 3
        metrics = {item.label: item.value for item in app.metric}
        assert metrics == {"Verified inflow": "Tk 100.00", "Evidence coverage": "Insufficient",
                           "Payment history": "Unavailable", "Balance history": "Unavailable"}
        snapshots = [payload for payload in technical_payloads(app)
                     if isinstance(payload, dict) and "window_days" in payload and "features" in payload]
        assert {snapshot["window_days"] for snapshot in snapshots} == {30, 60, 90}
        for table, snapshot in zip(app.dataframe, sorted(snapshots, key=lambda item: item["window_days"])):
            assert table.value.to_dict("records") == [
                {"Underwriting measure": humanize(name), "Value": display(value["value"]),
                 "Evidence notes": "; ".join(humanize(reason) for reason in value.get("reasons", ())),
                 "Contributing events": ", ".join(f"{identifier[:8]}...{identifier[-5:]}"
                     for identifier in value.get("contributing_event_ids", ()))}
                for name, value in snapshot["features"].items()]
        app.sidebar.radio[0].set_value("Assessment").run()
        app.button[0].click().run()
        assert not app.exception and app.session_state["assessment_id"]
        assert "Assessment withheld — Insufficient evidence" in [item.value for item in app.subheader]
        assert not app.metric
        assessment = transport.get(f"/api/v1/assessments/{app.session_state['assessment_id']}").json()
        assert assessment in technical_payloads(app)
        assert assessment["status"] == "INSUFFICIENT_EVIDENCE"
        assert assessment["display_score"] is None
        assert assessment["raw_probability"] is None and assessment["calibrated_probability"] is None
        rendered = "\n".join(item.value for item in app.markdown)
        assert "Complete balance history is unavailable" in rendered
        assert "Complete obligation history is unavailable" in rendered
        assert "Representative linked borrower outcomes have not yet been established" in rendered
        app.sidebar.radio[0].set_value("Explanation").run()
        assert not app.exception
        app.sidebar.radio[0].set_value("Audit Trail").run()
        assert not app.exception and app.json


def test_ui_empty_profile_preserves_unknown_inflow(service, monkeypatch):
    from streamlit.testing.v1 import AppTest
    original = APIClient.__init__
    with TestClient(create_app(service)) as transport:
        def initialize(self, base_url, token="", **kwargs):
            original(self, base_url, token, transport)
        monkeypatch.setattr(APIClient, "__init__", initialize)
        app = AppTest.from_file(Path("src/agrogami/ui/app.py").resolve(), default_timeout=10).run()
        app.sidebar.radio[0].set_value("Financial Profile").run()
        assert not app.exception and not app.error
        metrics = {item.label: item.value for item in app.metric}
        assert metrics["Verified inflow"] == "Unavailable"
        assert metrics["Evidence coverage"] == "Insufficient"
        assert metrics["Payment history"] == metrics["Balance history"] == "Unavailable"
        snapshots = [payload for payload in technical_payloads(app)
                     if isinstance(payload, dict) and "window_days" in payload and "features" in payload]
        assert len(snapshots) == 3
        assert all(snapshot["features"]["external_inflow_total"]["value"] is None for snapshot in snapshots)


def test_ui_withheld_assessment_does_not_call_complete_zero_balances_missing(service, monkeypatch):
    from streamlit.testing.v1 import AppTest
    events = [fixture_event(f"ui-zero-closing-{day}", day=day,
                            transaction_type=TransactionType.BALANCE_SNAPSHOT,
                            direction=TransactionDirection.NEUTRAL, amount=None, fee=None,
                            ownership="own", balance=Decimal("0"))
              for day in range(1, 31)]
    for source in fixture_sources(events):
        service.store.save(source)
    for event in events:
        service.store.save(event)
    cov = Coverage(applicant_id=APPLICANT, known_at=T0 - timedelta(seconds=1),
                   balance_complete_days=coverage(days=30, complete=True).observed_days)
    assessment = service.assessment(applicant_id=APPLICANT, t0=T0, coverage=cov)
    assert assessment.status == "INSUFFICIENT_EVIDENCE"
    assert assessment.feature_snapshot.features["balance_coverage"].value == 1
    assert assessment.feature_snapshot.features["observed_minimum_balance"].value == 0
    assert assessment.feature_snapshot.features["liquidity_floor"].value is None
    original = APIClient.__init__
    with TestClient(create_app(service)) as transport:
        def initialize(self, base_url, token="", **kwargs):
            original(self, base_url, token, transport)
        monkeypatch.setattr(APIClient, "__init__", initialize)
        app = AppTest.from_file(Path("src/agrogami/ui/app.py").resolve(), default_timeout=10)
        app.session_state["applicant"] = str(APPLICANT)
        app.session_state["assessment_id"] = str(assessment.assessment_id)
        app.run()
        app.sidebar.radio[0].set_value("Assessment").run()
        assert not app.exception and not app.error
        assert "Assessment withheld — Insufficient evidence" in [item.value for item in app.subheader]
        rendered = "\n".join(item.value for item in app.markdown)
        assert "Available balance evidence does not support a valid liquidity measure" in rendered
        assert "Complete balance history is unavailable" not in rendered
        assert assessment.model_dump(mode="json") in technical_payloads(app)

def test_prism_streamable_http_protocol_four_tools_auth_and_fairness(service):
    seed(service)
    snapshot = service.assessment(applicant_id=APPLICANT, t0=T0, coverage=coverage())
    report = fairness_metrics([0, 1, 0, 1], [0, 1, 0, 1], ["SYNTHETIC-A"] * 4, positive_label_definition="synthetic")
    run = EvaluationRun(dataset_id="SYNTHETIC", scope="SYNTHETIC_DEMO", metrics={}, fairness=report, limitations=("Synthetic only",))
    service.records.save(run)
    settings = Settings(_env_file=None, mcp_enabled=True, mcp_auth_token="view", demo_tokens={"review": "reviewer"})
    server, application = create_prism(service, settings)
    headers = {"Authorization": "Bearer view", "Accept": "application/json, text/event-stream"}
    with TestClient(application, base_url="http://127.0.0.1:8001") as client:
        assert client.post("/mcp", json={}).status_code == 401
        response = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "internal-test", "version": "1"}}})
        assert response.status_code == 200, response.text
        assert "result" in response.json()
        def call(method, params, token="view"):
            response = client.post("/mcp", headers=headers | {"Authorization": "Bearer " + token},
                json={"jsonrpc": "2.0", "id": 2, "method": method, "params": params})
            assert response.status_code == 200, response.text
            return response.json()["result"]
        tools = call("tools/list", {})["tools"]
        assert {t["name"] for t in tools} == {"get_evidence_ledger", "get_assessment_snapshot", "get_explanation_factors", "get_fairness_audit"}
        for name, arguments in [("get_evidence_ledger", {"applicant_id": str(APPLICANT)}),
                                ("get_assessment_snapshot", {"assessment_id": str(snapshot.assessment_id)}),
                                ("get_explanation_factors", {"assessment_id": str(snapshot.assessment_id)})]:
            result = call("tools/call", {"name": name, "arguments": arguments})
            assert not result.get("isError", False), result
            assert str(service.private_dir) not in json.dumps(result)
        args = {"name": "get_fairness_audit", "arguments": {"run_id": str(run.run_id)}}
        assert call("tools/call", args)["isError"]
        assert not call("tools/call", args, "review").get("isError", False)
        assert call("tools/call", {"name": "correct_event", "arguments": {}})["isError"]
        for name, arguments in [("get_assessment_snapshot", {"assessment_id": str(uuid4())}),
                                ("get_explanation_factors", {"assessment_id": str(uuid4())}),
                                ("get_fairness_audit", {"run_id": str(uuid4())})]:
            result = call("tools/call", {"name": name, "arguments": arguments}, "review")
            assert result["isError"]
            assert str(service.private_dir) not in json.dumps(result)
        empty = call("tools/call", {"name": "get_evidence_ledger", "arguments": {"applicant_id": str(uuid4())}})
        assert not empty.get("isError", False)


# ---------------------------------------------------------------- synthetic evaluation report and audit

EVALUATION_DIR = Path("data/evaluation")


def evaluation_app(service, monkeypatch, tokens=None):
    return TestClient(create_app(service, tokens=tokens or {"view": Role.viewer, "review": Role.reviewer}))


def test_evaluation_report_endpoint_is_viewer_readable_aggregate_only(service, monkeypatch):
    with evaluation_app(service, monkeypatch) as client:
        for headers in ({}, {"X-Agrogami-Token": "view"}, {"X-Agrogami-Token": "review"}):
            response = client.get("/api/v1/evaluation/report", headers=headers)
            assert response.status_code == 200
            body = response.json()
            assert body["scope"] == "SYNTHETIC_DEMO" and body["schema_version"] == "agrogami.evaluation-report.v1"
        text = response.text
        assert "audit_groups" not in text and "equalized_odds" not in text and '"gender"' not in text
        assert client.get("/api/v1/evaluation/report", headers={"X-Agrogami-Token": "wrong"}).status_code == 401
        assert APIClient("http://testserver", "view", client).evaluation_report()["dataset_id"] == body["dataset_id"]


def test_evaluation_report_missing_file_is_404_and_client_none(service, monkeypatch, tmp_path):
    monkeypatch.setenv("AGROGAMI_EVALUATION_REPORT_PATH", str(tmp_path / "absent.json"))
    monkeypatch.setenv("AGROGAMI_FAIRNESS_AUDIT_PATH", str(tmp_path / "absent-audit.json"))
    with evaluation_app(service, monkeypatch) as client:
        assert client.get("/api/v1/evaluation/report").status_code == 404
        assert APIClient("http://testserver", "view", client).evaluation_report() is None
        assert APIClient("http://testserver", "review", client).fairness_audit() is None


def test_synthetic_fairness_audit_is_reviewer_only(service, monkeypatch):
    with evaluation_app(service, monkeypatch) as client:
        assert client.get("/api/v1/evaluation/fairness-audit").status_code == 403  # local-demo viewer
        assert client.get("/api/v1/evaluation/fairness-audit", headers={"X-Agrogami-Token": "view"}).status_code == 403
        response = client.get("/api/v1/evaluation/fairness-audit", headers={"X-Agrogami-Token": "review"})
        assert response.status_code == 200
        audit = response.json()
        assert audit["scope"] == "SYNTHETIC_DEMO" and audit["real_data_fairness"] == "AWAITING_DATA"
        assert [s["scenario"] for s in audit["scenarios"]] == ["independent", "correlated"]
        with pytest.raises(ClientError) as denied:
            APIClient("http://testserver", "view", client).fairness_audit()
        assert denied.value.status == 403


def _fairness_page(service, monkeypatch, token, language="en"):
    from streamlit.testing.v1 import AppTest
    from agrogami.ui.i18n import LANGUAGE_STATE_KEY
    original = APIClient.__init__
    transport = evaluation_app(service, monkeypatch).__enter__()

    def initialize(self, base_url, token="", **kwargs):
        original(self, base_url, token, transport)
    monkeypatch.setattr(APIClient, "__init__", initialize)
    app = AppTest.from_file(Path("src/agrogami/ui/app.py").resolve(), default_timeout=60)
    app.session_state[LANGUAGE_STATE_KEY] = language
    app.run()
    if token:
        next(field for field in app.sidebar.text_input if field.label in ("Demo credential", "ডেমো ক্রেডেনশিয়াল (টোকেন)")
             ).set_value(token)
    app.sidebar.radio[0].set_value("Fairness & Evaluation").run()
    return app, transport


@pytest.mark.parametrize("language", ["en", "bn"])
def test_fairness_page_renders_synthetic_report_in_both_languages(service, monkeypatch, language):
    from agrogami.ui.i18n import t
    app, transport = _fairness_page(service, monkeypatch, "view", language)
    try:
        assert not app.exception and not app.error
        # One merged notice box: demo notice, synthetic-data notice and the real-outcomes limitation.
        notice = next(w.value for w in app.warning if t("demo.notice", language) in w.value)
        assert t("eval.notice", language) in notice and t("fair.not_evaluated", language) in notice
        assert not any(t("fair.not_evaluated", language) in i.value for i in app.info)
        headers = [h.value for h in app.subheader]
        for key in ("eval.s1", "eval.s2", "eval.s3", "audit_syn.title", "fair.stored_heading"):
            assert t(key, language) in headers
        rendered = "\n".join(item.value for item in app.markdown)
        assert '<td class="best"><strong>' in rendered and "±" in rendered and "LightGBM" in rendered
        assert "ROC-AUC" in rendered and t("eval.ref.flag_nobody", language) in rendered
        assert t("eval.col.predicted", language) in rendered and t("eval.col.observed", language) in rendered
        predicted_vs_observed = rendered.split(t("eval.cross_predicted", language))[-1].split("</table>")[0]
        assert " / " not in predicted_vs_observed.split("<tbody>")[1]  # two columns per cell, no slashes
        info = "\n".join(i.value for i in app.info)
        assert t("eval.lead_heading", language) in info and "\n- " in info
        assert len(app.tabs) >= 6  # five-seed and five-fold tables, one tab per model
        captions = "\n".join(item.value for item in app.caption)
        assert t("audit_syn.restricted", language) in captions  # viewer never sees group-level audit
        assert len(app.get("vega_lite_chart")) >= 6
    finally:
        transport.__exit__(None, None, None)


def test_fairness_page_shows_audit_to_reviewer(service, monkeypatch):
    from agrogami.ui.i18n import t
    app, transport = _fairness_page(service, monkeypatch, "review")
    try:
        assert not app.exception and not app.error
        assert t("audit_syn.label") in [w.value for w in app.warning]
        assert t("audit_syn.real_data") in [i.value for i in app.info]
        rendered = "\n".join(item.value for item in app.markdown)
        assert "Female" in rendered and "Rural" in rendered and "Wilson" not in rendered
    finally:
        transport.__exit__(None, None, None)


def test_fairness_page_without_report_keeps_not_evaluated(service, monkeypatch, tmp_path):
    from agrogami.ui.i18n import t
    monkeypatch.setenv("AGROGAMI_EVALUATION_REPORT_PATH", str(tmp_path / "absent.json"))
    app, transport = _fairness_page(service, monkeypatch, None)
    try:
        assert not app.exception and not app.error
        assert not app.info
        assert any(t("fair.not_evaluated") in w.value for w in app.warning)
        assert not any(t("eval.notice") in w.value for w in app.warning)
    finally:
        transport.__exit__(None, None, None)
