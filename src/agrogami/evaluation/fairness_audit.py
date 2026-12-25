"""Audit MECHANICS on synthetic audit attributes (not fairness evidence).

The synthetic population has no demographic attributes. Two seeded scenarios assign synthetic
audit attributes in a separate file (never model features): 'independent' (coin flips) and
'correlated' (area tied to the latent stability trait by a stated formula). The existing offline
audit (agrogami.fairness.metrics.fairness_metrics) runs on out-of-fold calibrated predictions,
flagging each borrower at the group-blind Youden threshold of the fold that scored them.
"""
import json
from math import exp
from pathlib import Path
from typing import Literal
import numpy as np
from pydantic import FiniteFloat as F, Field
from agrogami.evaluation.contracts import SyntheticScoped
from agrogami.fairness.metrics import FairnessReport, Rate, fairness_metrics, rate
from agrogami.risk.models import ValidationScope
from agrogami.schemas import Contract
from agrogami.synthetic.pipeline import REPORT_CAVEAT

AUDIT_SCHEMA = "agrogami.synthetic-fairness-audit.v1"
GROUPS_SCHEMA = "agrogami.synthetic-audit-groups.v1"
LABEL = "Audit mechanics on synthetic audit attributes: not fairness evidence"
BOOTSTRAP_REPLICATES = 2000
BOOTSTRAP_SEED = 0
# Per-scenario generator streams: SeedSequence([population seed, scenario index]).
SCENARIO_STREAMS = {"independent": 1, "correlated": 2}
CORRELATED_RULE = ("P(area = rural) = 1 / (1 + exp(-(0.66 - stability) / 0.15)), using the latent stability trait "
                   "and the label rule's own standardisation (mean 0.66, scale 0.15), coefficient 1 and no intercept, "
                   "so P(rural) = 0.5 at mean stability; one uniform draw per borrower. Not tuned to any gap.")
INDEPENDENT_RULE = ("gender = female if u1 < 0.5 else male; area = rural if u2 < 0.5 else urban; u1, u2 independent "
                    "uniform draws per borrower, unrelated to traits, features or labels.")


class AuditGroups(SyntheticScoped):
    schema_version: Literal["agrogami.synthetic-audit-groups.v1"] = GROUPS_SCHEMA
    purpose: str
    population_seed: int
    scenarios: dict[str, dict[str, str]] = Field(description="scenario -> rule and seed description")
    attributes: dict[str, dict[str, dict[str, str]]] = Field(description="scenario -> sample_id -> attribute -> value")


def assign_groups(population: dict[str, dict], population_seed: int) -> dict[str, dict[str, dict[str, str]]]:
    ids = sorted(population)
    out: dict[str, dict[str, dict[str, str]]] = {}
    rng = np.random.default_rng(np.random.SeedSequence([population_seed, SCENARIO_STREAMS["independent"]]))
    draws = rng.random((len(ids), 2))
    out["independent"] = {sid: {"gender": "female" if a < 0.5 else "male", "area": "rural" if b < 0.5 else "urban"}
                          for sid, (a, b) in zip(ids, draws)}
    rng = np.random.default_rng(np.random.SeedSequence([population_seed, SCENARIO_STREAMS["correlated"]]))
    draws = rng.random(len(ids))
    out["correlated"] = {}
    for sid, u in zip(ids, draws):
        stability = float(population[sid]["traits"]["stability"])
        p_rural = 1 / (1 + exp(-(0.66 - stability) / 0.15))
        out["correlated"][sid] = {"area": "rural" if u < p_rural else "urban"}
    return out


class GroupRow(Contract):
    group: str
    count: int
    default_rate: Rate
    flagged_rate: Rate
    tpr: Rate
    fpr: Rate
    mean_predicted_default_rate: F
    observed_default_rate: F


class AttributeAudit(Contract):
    attribute: str
    groups: tuple[GroupRow, ...]
    equalized_odds_difference: F | None
    equalized_odds_bootstrap_95: tuple[F, F] | None
    bootstrap_replicates_used: int
    undefined_reasons: tuple[str, ...]
    fairness_report: FairnessReport


class ScenarioAudit(Contract):
    scenario: str
    rule: str
    expectation: str
    attributes: tuple[AttributeAudit, ...]


class FairnessAudit(SyntheticScoped):
    schema_version: Literal["agrogami.synthetic-fairness-audit.v1"] = AUDIT_SCHEMA
    label: str
    model: str
    predictions: str
    threshold_rule: str
    fold_thresholds: dict[str, F]
    bootstrap: str
    real_data_fairness: Literal["AWAITING_DATA"] = "AWAITING_DATA"
    groups_file_sha256: str
    scenarios: tuple[ScenarioAudit, ...]


def audit_attribute(attribute: str, groups: list[str], labels: np.ndarray, flags: np.ndarray, probs: np.ndarray,
                    rng: np.random.Generator) -> AttributeAudit:
    definition = "Flagged = calibrated OOF default probability >= the scoring fold's Youden threshold (default = positive)"
    report = fairness_metrics(labels.tolist(), flags.tolist(), groups, positive_label_definition=definition)
    rows = []
    group_array = np.asarray(groups)
    for name, metrics in report.groups.items():
        members = group_array == name
        rows.append(GroupRow(group=name, count=metrics.count,
                             default_rate=rate(int(labels[members].sum()), int(members.sum())),
                             flagged_rate=metrics.selection_rate, tpr=metrics.tpr, fpr=metrics.fpr,
                             mean_predicted_default_rate=float(probs[members].mean()),
                             observed_default_rate=float(labels[members].mean())))
    replicates = []
    n = len(labels)
    for _ in range(BOOTSTRAP_REPLICATES):
        index = rng.integers(0, n, n)
        value = fairness_metrics(labels[index].tolist(), flags[index].tolist(), group_array[index].tolist(),
                                 positive_label_definition=definition).equalized_odds_difference
        if value is not None:
            replicates.append(value)
    interval = (float(np.percentile(replicates, 2.5)), float(np.percentile(replicates, 97.5))) if replicates else None
    return AttributeAudit(attribute=attribute, groups=tuple(rows), equalized_odds_difference=report.equalized_odds_difference,
                          equalized_odds_bootstrap_95=interval, bootstrap_replicates_used=len(replicates),
                          undefined_reasons=report.undefined_reasons, fairness_report=report)


def run_audit(data_dir: Path, evaluation_dir: Path, *, model: str = "lightgbm", log=print) -> tuple[AuditGroups, FairnessAudit]:
    import hashlib
    report = json.loads((evaluation_dir / "report.json").read_text(encoding="utf-8"))
    oof = json.loads((evaluation_dir / "oof_predictions.json").read_text(encoding="utf-8"))
    population = {r["sample_id"]: r for r in map(json.loads, (data_dir / "population.jsonl").read_text(encoding="utf-8").splitlines()) if r}
    manifest = json.loads((data_dir / "generation_manifest.json").read_text(encoding="utf-8"))
    population_seed = int(manifest["seed"])
    if oof["dataset_id"] != report["dataset_id"]:
        raise ValueError("OOF predictions and report describe different datasets")
    attributes = assign_groups(population, population_seed)
    groups_doc = AuditGroups(
        scope=ValidationScope.SYNTHETIC_DEMO, dataset_id=report["dataset_id"], caveat=REPORT_CAVEAT,
        purpose=("SYNTHETIC audit attributes for exercising the offline fairness audit. Never model features; "
                 "not demographic facts about anyone."),
        population_seed=population_seed,
        scenarios={"independent": {"rule": INDEPENDENT_RULE, "seed": f"SeedSequence([{population_seed}, 1])"},
                   "correlated": {"rule": CORRELATED_RULE, "seed": f"SeedSequence([{population_seed}, 2])"}},
        attributes=attributes)
    groups_path = evaluation_dir / "audit_groups.json"
    groups_path.write_text(groups_doc.model_dump_json(indent=1) + "\n", encoding="utf-8")
    thresholds = {str(f["fold"]): float(f["threshold"]) for f in report["cross_validation"]["folds"][model]}
    rows = sorted(oof["predictions"][model], key=lambda r: r["sample_id"])
    ids = [r["sample_id"] for r in rows]
    if set(ids) != set(population):
        raise ValueError("OOF predictions must cover every borrower exactly once")
    labels = np.asarray([r["label"] for r in rows], dtype=int)
    probs = np.asarray([r["probability"] for r in rows], dtype=float)
    flags = np.asarray([int(r["probability"] >= thresholds[str(r["fold"])]) for r in rows], dtype=int)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    expectations = {"independent": "No gap beyond sampling noise is expected.",
                    "correlated": ("Default rates are expected to differ by area (stability drives both area and the "
                                   "label), so one shared threshold can give different error rates.")}
    scenarios = []
    for scenario, assigned in attributes.items():
        names = sorted(next(iter(assigned.values())))
        audits = tuple(audit_attribute(a, [assigned[s][a] for s in ids], labels, flags, probs, rng) for a in names)
        scenarios.append(ScenarioAudit(scenario=scenario, rule=groups_doc.scenarios[scenario]["rule"],
                                       expectation=expectations[scenario], attributes=audits))
        log(f"  scenario {scenario}: {', '.join(names)}")
    audit = FairnessAudit(
        scope=ValidationScope.SYNTHETIC_DEMO, dataset_id=report["dataset_id"], caveat=REPORT_CAVEAT, label=LABEL,
        model=model, predictions=f"oof_predictions.json ({model}; each borrower scored by a fold model that never saw them)",
        threshold_rule=("Group-blind: each borrower is flagged at the Youden's-J threshold chosen on the calibration split "
                        "of the fold that scored them (the report's operating-threshold rule). No per-group thresholds; "
                        "no threshold is chosen on the scored rows."),
        fold_thresholds=thresholds,
        bootstrap=(f"Equalised-odds gap = max(TPR gap, FPR gap) from fairness_metrics; 95% percentile interval over "
                   f"{BOOTSTRAP_REPLICATES} borrower resamples with replacement (numpy seed {BOOTSTRAP_SEED}); "
                   "replicates where a group lacks a class are skipped and counted."),
        groups_file_sha256=hashlib.sha256(groups_path.read_bytes()).hexdigest(), scenarios=tuple(scenarios))
    (evaluation_dir / "fairness_audit.json").write_text(audit.model_dump_json(indent=1) + "\n", encoding="utf-8")
    (evaluation_dir / "AUDIT_GROUPS_DATA_CARD.md").write_text(data_card(groups_doc, audit), encoding="utf-8")
    return groups_doc, audit


def data_card(groups: AuditGroups, audit: FairnessAudit) -> str:
    counts = []
    for scenario, assigned in groups.attributes.items():
        for attribute in sorted(next(iter(assigned.values()))):
            values = sorted({v[attribute] for v in assigned.values()})
            counts.append(f"| {scenario} | {attribute} | " + ", ".join(
                f"{v}: {sum(x[attribute] == v for x in assigned.values())}" for v in values) + " |")
    return f"""# SYNTHETIC audit attributes — data card

**These attributes are invented.** They exist only to exercise the offline fairness audit
(`agrogami.fairness.metrics`). They are not demographic facts about anyone, are never model
features, and live only in `data/evaluation/audit_groups.json`, separate from the population and
the model inputs. Results built on them are *{LABEL.lower()}*; real-data fairness is awaiting data.

| Item | Value |
|---|---|
| Population | `{groups.dataset_id}` ({len(next(iter(groups.attributes.values())))} borrowers) |
| Independent scenario | {INDEPENDENT_RULE} Seed `SeedSequence([{groups.population_seed}, 1])`. |
| Correlated scenario | {CORRELATED_RULE} Seed `SeedSequence([{groups.population_seed}, 2])`. |
| Predictions audited | {audit.predictions} |
| Threshold | {audit.threshold_rule} |
| Interval method | {audit.bootstrap} |

| Scenario | Attribute | Counts |
|---|---|---|
{chr(10).join(counts)}

Regenerate with `python scripts/audit_synthetic_fairness.py` after `python scripts/evaluate_models.py`.
"""
