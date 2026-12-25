"""Wrong access codes are slowed down, and every applicant read with a right one is logged. Synthetic data only."""
import json
from types import SimpleNamespace
from urllib.parse import urlencode

from fastapi.testclient import TestClient
import pytest

from agrogami import attempts
from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.authorization import Role
from agrogami.config import Settings
from agrogami.fixtures import APPLICANT, T0, coverage, fixture_event, fixture_sources
from agrogami.lending.settings import DEMO_LENDER_ID, LendingSettings
from agrogami.lending.sharing import Access, Section, Sharing, log_staff_read
from agrogami.schemas import utcnow
from agrogami.storage import Store
from agrogami.workbench.cases import PATTERNS_APPLICANT_ID

TOKENS = {"synthetic-admin": Role.admin, "synthetic-viewer": Role.viewer}
ADMIN, VIEWER = ({"X-Agrogami-Token": token} for token in TOKENS)


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
    service = ApplicationService(Store(f"sqlite:///{(tmp_path / 'log.db').as_posix()}"), tmp_path / "private")
    event = fixture_event("logged-inflow")
    source = fixture_sources([event])[0]
    service.store.save(source)
    service.store.save(event)
    snapshot = service.assessment(applicant_id=APPLICANT, t0=T0, coverage=coverage())
    sharing = Sharing(service.store.engine)
    yield SimpleNamespace(service=service, sharing=sharing, event=event, source=source, snapshot=snapshot,
                          client=TestClient(create_app(service, tokens=TOKENS)),
                          log=lambda applicant=APPLICANT: sharing.journal.newest("access", Access, applicant_id=applicant))
    service.store.engine.dispose()


# ---- wrong access codes

def test_wrong_codes_must_wait(world, monkeypatch):
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(attempts.WrongCodes.__init__, "__defaults__", (lambda: clock.now,))
    client = TestClient(create_app(world.service, tokens=TOKENS))
    url = f"/api/v1/applicants/{APPLICANT}/events"
    guess = lambda headers: client.get(url, headers=headers)  # noqa: E731
    for _ in range(30):
        assert guess({}).status_code == 401  # no code at all is not a guess
    for _ in range(attempts.MAX_WRONG):
        assert guess({"X-Agrogami-Token": "wrong"}).status_code == 401
    blocked = guess({"X-Agrogami-Token": "wrong"})
    assert blocked.status_code == 429 and 0 < int(blocked.headers["retry-after"]) <= attempts.WINDOW_SECONDS
    # A right code gets the same answer, so waiting visitors learn nothing.
    assert (guess(ADMIN).status_code, guess(ADMIN).json()) == (429, blocked.json())
    # Someone else is not affected, and pages without a code still answer.
    assert guess({**ADMIN, "CF-Connecting-IP": "203.0.113.7"}).status_code == 200
    assert client.get("/health").status_code == 200
    clock.now += attempts.WINDOW_SECONDS
    assert guess(ADMIN).status_code == 200


def test_wrong_codes_are_counted_per_visitor():
    def address(header, host="127.0.0.1"):
        return attempts.visitor_address(SimpleNamespace(headers={"cf-connecting-ip": header} if header else {},
                                                        client=SimpleNamespace(host=host)))
    assert address("203.0.113.7") != address("203.0.113.8")
    assert address("2001:db8:0:1::1") == address("2001:db8:0:1:ffff::9") != address("2001:db8:0:2::1")
    assert address("::ffff:203.0.113.7") == address("203.0.113.7")
    assert address(None, "10.0.0.5") == "10.0.0.5" and address("nonsense") == "unknown"


def test_memory_for_wrong_codes_is_limited(monkeypatch):
    monkeypatch.setattr(attempts, "MAX_ADDRESSES", 3)
    counter = attempts.WrongCodes()
    for number in range(10):
        counter.add(f"10.0.0.{number}")
    assert len(counter._wrong) == 3


# ---- the read log

def test_older_applicant_routes_log_each_read(world):
    snapshot = world.snapshot.assessment_id
    paths = {f"/api/v1/applicants/{APPLICANT}/events": Section.transactions,
             f"/api/v1/applicants/{APPLICANT}/features?" + urlencode({"scoring_time": T0.isoformat()}): Section.summary,
             f"/api/v1/applicants/{APPLICANT}/feature-snapshots": Section.summary,
             f"/api/v1/applicants/{APPLICANT}/assessments": Section.assessment,
             f"/api/v1/assessments/{snapshot}": Section.assessment,
             f"/api/v1/assessments/{snapshot}/explanation": Section.reasons,
             f"/api/v1/sources/{world.source.source_id}": Section.transactions}
    for count, (path, section) in enumerate(paths.items(), start=1):
        assert world.client.get(path, headers=ADMIN).status_code == 200, path
        log = world.log()
        assert len(log) == count, path
        assert (log[0].actor, log[0].channel, log[0].sections, log[0].allowed) == ("agrogami_staff", "api", (section,), True)


def test_refused_reads_are_not_logged_as_reads(world):
    for path in (f"/api/v1/applicants/{APPLICANT}/events", f"/api/v1/evidence/applicants/{PATTERNS_APPLICANT_ID}/ledger"):
        assert world.client.get(path).status_code == 401
        assert world.client.get(path, headers=VIEWER).status_code == 403
    assert world.log() == [] and world.log(PATTERNS_APPLICANT_ID) == []


def test_evidence_routes_log_in_the_main_ledger(world):
    base = "/api/v1/evidence/applicants"
    for count, path in enumerate(("", "/ledger", "/checks", "/signals"), start=1):
        assert world.client.get(f"{base}/{PATTERNS_APPLICANT_ID}{path}", headers=ADMIN).status_code == 200
        assert len(world.log(PATTERNS_APPLICANT_ID)) == count
    listed = world.client.get(base, headers=ADMIN).json()
    assert len(world.log(PATTERNS_APPLICANT_ID)) == 5 and len(listed) >= 2


def test_staff_reads_never_push_lender_reads_out_of_the_borrower_view(world):
    world.sharing.log(Access(applicant_id=APPLICANT, lender_id=DEMO_LENDER_ID, actor="lender_key", channel="api",
                             sections=(Section.summary,), allowed=False, reason="NO_CONSENT", created_at=utcnow()))
    for _ in range(150):
        log_staff_read(world.service.store.engine, APPLICANT, Section.summary)
    shown = world.client.get(f"/api/v1/lending/applicants/{APPLICANT}/accesses", headers=ADMIN).json()
    assert [a["reason"] for a in shown if a["lender_name"]] == ["NO_CONSENT"]
    staff = [a for a in shown if a["lender_name"] is None]
    assert sum(a["times"] for a in staff) == 150 and len(staff) <= 2  # two only if midnight passes during the test


# ---- names without a value

def test_a_setting_without_a_value_counts_as_not_set(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no .env here
    for name in ("AGROGAMI_DEMO_TOKENS", "AGROGAMI_APPLICANT_GRANTS", "AGROGAMI_MCP_AUTH_TOKEN",
                 "AGROGAMI_LENDING_DESK_USERS", "AGROGAMI_LENDING_PASSPORT_KEY"):
        monkeypatch.setenv(name, "")
    settings, lending = Settings(), LendingSettings()
    assert settings.demo_tokens == {} and settings.applicant_grants == {} and settings.mcp_auth_token is None
    assert lending.desk_users == {} and lending.passport_key is None
    monkeypatch.setenv("AGROGAMI_LENDING_DESK_USERS", json.dumps({"code": {"role": "auditor", "name": "auditor-1"}}))
    assert LendingSettings().desk_users["code"].name == "auditor-1"
    monkeypatch.setenv("AGROGAMI_LENDING_DESK_USERS", "{SECRET-CODE")
    with pytest.raises(ValueError) as error:
        LendingSettings()
    assert "SECRET-CODE" not in str(error.value)
