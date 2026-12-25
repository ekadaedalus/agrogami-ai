"""Evaluate the SYNTHETIC_DEMO models: seeds, comparison, CV, ROC, fit curves, ablation, SHAP.

Reads data/synthetic and the shipped demo models (read only); fits experiment models in memory;
writes data/evaluation/report.json (+ oof_predictions.json) and prints a plain-text summary.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from agrogami.evaluation.experiments import SEEDS, GateFailure, run, write_report  # noqa: E402
from agrogami.evaluation.summary import summary_text  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "synthetic")
    parser.add_argument("--models", type=Path, default=ROOT / "private_data" / "demo" / "models")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "evaluation")
    parser.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    parser.add_argument("--dataset-b", type=Path, default=ROOT / "data" / "synthetic_b",
                        help="Cross-dataset B (same generator, other seed); skipped when absent")
    parser.add_argument("--dataset-c", type=Path, default=ROOT / "data" / "synthetic_shifted",
                        help="Cross-dataset C (stressed trait profile); skipped when absent")
    parser.add_argument("--no-cross", action="store_true", help="Skip cross-dataset generalisation")
    parser.add_argument("--quiet", action="store_true", help="Suppress progress lines (summary still printed)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    log = (lambda _: None) if args.quiet else (lambda line: print(line, flush=True))
    try:
        cross = None if args.no_cross else {name: path for name, path in (("B", args.dataset_b), ("C", args.dataset_c))
                                            if (path / "population.jsonl").is_file()}
        report = run(args.data, args.models, args.out, seeds=tuple(args.seeds), log=log, cross_sources=cross or None)
    except GateFailure as error:
        print(f"GATE FAILED: {error}", file=sys.stderr)
        return 2
    path = write_report(report, args.out)
    print(summary_text(report))
    print(f"\nWrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
