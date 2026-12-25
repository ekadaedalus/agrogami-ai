"""Container start of the API: use the risk model that belongs to the imported synthetic demo, then run uvicorn."""
import os
from pathlib import Path
import sys

MODEL_SETTINGS = {"AGROGAMI_RISK_MODEL_PATH", "AGROGAMI_CALIBRATOR_PATH", "AGROGAMI_SHAP_BACKGROUND_PATH"}


def model_settings(backend_env: Path) -> dict[str, str]:
    """Only the model paths. The database and folders in this file describe the PC it was built on."""
    if not backend_env.is_file():
        return {}
    pairs = (line.partition("=") for line in backend_env.read_text(encoding="utf-8").splitlines())
    return {name: value.strip() for name, _, value in pairs if name in MODEL_SETTINGS}


if __name__ == "__main__":
    if os.environ.get("AGROGAMI_LOCAL_DEMO_MODE") != "false":
        sys.exit("Refusing to start: AGROGAMI_LOCAL_DEMO_MODE must be false on a server")
    models = model_settings(Path("private_data/demo/backend.env"))
    if not models:
        print("No risk model was imported: every score will be withheld", flush=True)
    os.environ.update(models)
    os.execvp(sys.executable, [sys.executable, "-m", "uvicorn", "agrogami.api.app:app",
                               "--host", "0.0.0.0", "--port", "8000", "--no-access-log"])
