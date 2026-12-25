"""The lender desk shows the same reasons as the public demo, and only when the borrower shared them. Synthetic data only."""
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.authorization import Role
from agrogami.demo.stories import reasons
from agrogami.explainability.core import explain_tree
from agrogami.lending.settings import DEMO_LENDER_ID
from agrogami.lending.sharing import Section, Sharing
from agrogami.risk.models import TreeHyperparameters
from agrogami.storage import Store
from agrogami.synthetic.identities import RAHIM_APPLICANT_ID
from agrogami.synthetic.ledger import next_assessment_time
from agrogami.synthetic.pipeline import FEATURE_DEFINITIONS, fit_calibrated, load_splits
from agrogami.synthetic.rahim import build_rahim
from agrogami.workbench.dossier import Dossier

DATA = Path(__file__).resolve().parents[3] / "data" / "synthetic"


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    train, calibration, _ = load_splits(DATA)
    model, calibrator = fit_calibrated("lightgbm", train, calibration, version="SYNTHETIC-test-lightgbm",
                                       hyperparameters=TreeHyperparameters(), lr_c=0.5)
    folder = tmp_path_factory.mktemp("lender-reasons")
    found = ApplicationService(Store("sqlite:///" + (folder / "main.db").as_posix()), folder, model=model,
        calibrator=calibrator, explanation_provider=lambda features: explain_tree(model, features,
            background=[list(row) for row in train.values[:100]], background_identity="SYNTHETIC-test-background",
            feature_definitions=FEATURE_DEFINITIONS))
    build_rahim(found, next_assessment_time())
    yield found
    found.store.engine.dispose()


def test_the_desk_shows_the_demo_reasons_only_when_shared(service, monkeypatch):
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
    monkeypatch.setenv("AGROGAMI_LENDING_DESK_USERS", "")
    path, headers = f"/api/v1/lending/desk/cases/{RAHIM_APPLICANT_ID}", {"X-Agrogami-Token": "synthetic-admin"}
    sharing = Sharing(service.store.engine)
    with TestClient(create_app(service, tokens={"synthetic-admin": Role.admin})) as client:
        sharing.grant(RAHIM_APPLICANT_ID, DEMO_LENDER_ID, (Section.summary, Section.assessment), 7)
        hidden = client.get(path, headers=headers)
        assert set(hidden.json()["sections"]) == {"summary", "assessment"} and "share_percent" not in hidden.text
        sharing.grant(RAHIM_APPLICANT_ID, DEMO_LENDER_ID, (Section.reasons,), 7)
        shown = client.get(path, headers=headers).json()["sections"]
    demo = reasons(Dossier(service, RAHIM_APPLICANT_ID)).model_dump(mode="json")
    assert set(shown) == {"reasons"} and len(shown["reasons"]["measures"]) == 7
    assert shown["reasons"]["measures"] == demo["reasons"] and shown["reasons"]["window_days"] == demo["window_days"]
    assert "display_score" not in shown["reasons"] and "score" not in shown["reasons"]
