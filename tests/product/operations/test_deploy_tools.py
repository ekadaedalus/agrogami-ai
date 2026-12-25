"""Import, start and load-test tools, and the promises the deployment files make. Docker itself is not used here."""
import json
from pathlib import Path
import re

import pytest
from sqlalchemy import create_engine, inspect, text

from agrogami.application import ApplicationService
from agrogami.fixtures import APPLICANT, fixture_event, fixture_sources
from agrogami.schemas import utcnow
from agrogami.storage import Store
from agrogami.synthetic.identities import ABSTENTION_APPLICANT_ID
from deploy import load_test, seed, start_api
from scripts.prepare_demo import abstention_scenario

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def bundle(tmp_path):
    folder = tmp_path / "bundle"
    folder.mkdir()
    store = Store(f"sqlite:///{(folder / seed.DATABASE).as_posix()}")
    abstention_scenario(ApplicationService(store, folder / "private"), ABSTENTION_APPLICANT_ID, utcnow())
    with store.engine.begin() as connection:
        connection.execute(text("CREATE TABLE lending_keys (id TEXT)"))
    store.engine.dispose()
    (folder / "backend.env").write_text("AGROGAMI_DATABASE_URL=sqlite:///pc.db\nAGROGAMI_RISK_MODEL_PATH=models/tree\n",
                                        encoding="utf-8")
    return folder


def test_seed_copies_everything_once(bundle, database_url, tmp_path):
    target = tmp_path / "target"
    message = seed.seed(database_url, bundle, target)
    assert "canonical_events: 2" in message and "event_corrections: 1" in message
    assert "Not imported, because they are not demo evidence: lending_keys" in message
    original, copy = Store(f"sqlite:///{(bundle / seed.DATABASE).as_posix()}"), Store(database_url)
    try:
        before, after = (ApplicationService(s, tmp_path) for s in (original, copy))
        assert copy.events(ABSTENTION_APPLICANT_ID) == original.events(ABSTENTION_APPLICANT_ID)
        assert (after.records.assessments(ABSTENTION_APPLICANT_ID)
                == before.records.assessments(ABSTENTION_APPLICANT_ID) != [])
        assert inspect(copy.engine).has_table("operations_health_checks")
    finally:
        original.engine.dispose()
        copy.engine.dispose()
    assert len(list((target / "private" / "objects").iterdir())) == 1
    assert not list(target.rglob("*.db"))
    assert seed.seed(database_url, bundle, target) == "The database already has data. Nothing was changed."


def test_seed_refuses_a_record_that_is_not_synthetic(bundle, database_url, tmp_path):
    event = fixture_event("not-marked")
    source = fixture_sources([event])[0].model_copy(update={"synthetic": False})
    store = Store(f"sqlite:///{(bundle / seed.DATABASE).as_posix()}")
    store.save(source)
    store.engine.dispose()
    with pytest.raises(seed.SeedError) as error:
        seed.seed(database_url, bundle, tmp_path / "target")
    assert str(source.source_id) not in str(error.value) and str(APPLICANT) not in str(error.value)
    target = create_engine(Store(database_url).engine.url)
    with target.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM sources")) == 0
    target.dispose()


def test_api_start_takes_only_model_paths_from_the_pc_settings(bundle, tmp_path):
    assert start_api.model_settings(bundle / "backend.env") == {"AGROGAMI_RISK_MODEL_PATH": "models/tree"}
    assert start_api.model_settings(tmp_path / "missing") == {}


@pytest.mark.parametrize("url,local", [("http://127.0.0.1:8000", True), ("http://localhost:8000", True),
    ("http://api:8000", True), ("https://agrogami.jmmn.tech", False), ("http://20.1.2.3", False), ("nonsense", False)])
def test_load_test_knows_a_local_address(url, local):
    assert load_test.is_this_machine(url) is local


def test_load_test_refuses_a_public_site_without_permission(capsys):
    with pytest.raises(SystemExit):
        load_test.main(["--url", "https://agrogami.jmmn.tech"])
    assert "--allow-public" in capsys.readouterr().err


def test_load_test_figures():
    assert load_test.percentile([], .5) is None
    assert load_test.percentile([float(n) for n in range(1, 101)], .95) == 95.0
    assert load_test.viewer_token({"AGROGAMI_DEMO_TOKENS": json.dumps({"a": "admin", "b": "viewer"})}) == "b"
    assert load_test.viewer_token({"AGROGAMI_DEMO_TOKENS": '{"a": "reviewer"}'}) is None
    assert load_test.viewer_token({"AGROGAMI_DEMO_TOKENS": '{"a": "admin"}'}) == "a"  # the one code of the public site


def services() -> dict[str, str]:
    """Split docker-compose.yml into its service blocks, without a YAML package."""
    text_ = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    body = re.search(r"^services:\n(.*?)^networks:", text_, re.S | re.M).group(1)
    parts = re.split(r"^  (\w+):\n", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def test_compose_keeps_its_promises():
    blocks = services()
    assert {"web", "api", "worker", "postgres"} <= blocks.keys()
    assert "ports:" not in blocks["postgres"]
    published = [line for block in blocks.values() for line in re.findall(r"ports: \[(.*)\]", block)]
    assert published and all(re.fullmatch(r'"127\.0\.0\.1:\d+:\d+"', line) for line in published)
    text_ = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "x-service: &service\n  restart: unless-stopped" in text_
    assert re.findall(r"^ {4}restart: (.*)$", text_, re.M) == ['"no"']  # only the one-time setup
    assert 'AGROGAMI_LOCAL_DEMO_MODE: "false"' in text_ and "AGROGAMI_ENV: deployment" in text_


def test_every_server_setting_is_listed_without_a_value_and_reaches_a_container():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    lines = (ROOT / "deploy" / "env.example").read_text(encoding="utf-8").splitlines()
    listed = [line for line in lines if line and not line.startswith("#")]
    assert all(re.fullmatch(r"[A-Z_]+=", line) for line in listed)
    names = {line[:-1] for line in listed}
    assert names == set(re.findall(r"\$\{([A-Z_]+)", compose))
    for name in names - {"POSTGRES_PASSWORD", "AGROGAMI_IMAGE_TAG"}:
        assert f"  {name}: ${{{name}:" in compose
    # Counts of real records stay on the owner's PC, and no container gets the whole .env file.
    assert "env_file" not in compose and not re.search(r"^\s+AGROGAMI_TRUST_REAL_TOTALS_PATH:", compose, re.M)
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    server_only = {"POSTGRES_PASSWORD", "AGROGAMI_IMAGE_TAG"}
    for name in (names - server_only) | {"AGROGAMI_TRUST_REAL_TOTALS_PATH", "AGROGAMI_TEST_POSTGRES_URL"}:
        assert re.search(rf"^(# )?{name}=", example, re.M), name


def test_every_setting_of_the_web_product_is_passed_on():
    from agrogami.api.routers.operations import OperationsSettings
    from agrogami.api.routers.trust import TrustSettings
    from agrogami.channels.settings import ChannelsSettings
    from agrogami.chat.settings import ChatSettings
    from agrogami.lending.settings import LendingSettings
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    names = {f"{group.model_config['env_prefix']}{field}".upper() for group in
             (OperationsSettings, TrustSettings, ChannelsSettings, ChatSettings, LendingSettings)
             for field in group.model_fields}
    missing = {name for name in names if not re.search(rf"^\s+{name}: \$\{{{name}:-", compose, re.M)}
    assert missing == {"AGROGAMI_TRUST_REAL_TOTALS_PATH"}  # stays on the owner's PC
    bot = services()["telegram"]
    assert "profiles: [telegram]" in bot and "access-env" not in bot and "DATABASE" not in bot and "volumes" not in bot
    assert "COPY scripts/run_telegram.py" in (ROOT / "Dockerfile").read_text(encoding="utf-8")


def test_tunnel_sends_the_same_paths_to_the_api_as_the_web_app():
    tunnel = (ROOT / "deploy" / "cloudflared.example.yml").read_text(encoding="utf-8")
    pattern = re.search(r"path: (\S+)\n\s+service: http://api:8000", tunnel).group(1)
    for path in ("/api/v1/x", "/docs", "/health", "/ready"):
        assert re.search(pattern, path)
    for path in ("/", "/system", "/documents", "/healthy"):
        assert not re.search(pattern, path)
    rewrites = (ROOT / "frontend" / "next.config.ts").read_text(encoding="utf-8")
    assert {p.split("/")[1] for p in re.findall(r'source: "([^"]+)"', rewrites)} == {"api", "docs", "health", "ready"}
