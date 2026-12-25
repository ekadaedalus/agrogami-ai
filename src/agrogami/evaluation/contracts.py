"""Versioned report contract for data/evaluation/report.json (read by the app).

Every number is full precision. Undefined ratios are null, never 0. Scope is always SYNTHETIC_DEMO:
these results describe recovery of a synthetic labelling rule, not borrower underwriting.
"""
from typing import Literal
from pydantic import FiniteFloat, Field, model_validator
from agrogami.risk.models import ValidationScope
from agrogami.schemas import Contract
from agrogami.synthetic.pipeline import REPORT_CAVEAT

REPORT_SCHEMA = "agrogami.evaluation-report.v1"
OOF_SCHEMA = "agrogami.oof-predictions.v1"
F = FiniteFloat
DiagnosisCode = Literal["OVERFITTING", "UNDERFITTING", "WELL_FITTED"]


class SyntheticScoped(Contract):
    scope: ValidationScope
    dataset_id: str = Field(min_length=1)
    caveat: str

    @model_validator(mode="after")
    def synthetic_only(self):
        if self.scope != ValidationScope.SYNTHETIC_DEMO:
            raise ValueError("evaluation reports are SYNTHETIC_DEMO only")
        if self.caveat != REPORT_CAVEAT:
            raise ValueError("the synthetic recovery caveat must be carried verbatim")
        return self


class Summary(Contract):
    mean: F | None
    sd: F | None = Field(description="Sample standard deviation (n-1)")
    n: int
    undefined_in: int = 0


class Change(Contract):
    mean_change: F | None = Field(description="variant mean - full-model mean")
    paired_sd: F | None = Field(description="Sample SD of the per-seed paired differences")


class ConfusionCounts(Contract):
    tp: int
    fp: int
    tn: int
    fn: int


class ThresholdMetrics(Contract):
    accuracy: F
    precision: F | None
    recall: F | None
    specificity: F | None
    f1: F | None
    error_rate: F
    roc_auc: F | None
    brier: F | None
    confusion: ConfusionCounts
    flagged_share: F


class SeedRun(Contract):
    seed: int
    threshold: F | None
    youden_j: F | None
    train_rows: int
    calibration_rows: int
    test_rows: int
    test_defaults: int
    metrics: ThresholdMetrics


class SeedSeries(Contract):
    per_seed: tuple[SeedRun, ...]
    summary: dict[str, Summary]


class SeedsExperiment(Contract):
    design: str
    models: dict[str, SeedSeries]
    references: dict[str, SeedSeries]


class ComparisonRow(Contract):
    name: str
    kind: Literal["model", "reference"]
    metrics: dict[str, Summary]
    best_in: tuple[str, ...] = ()


class LeadNote(Contract):
    metric: str
    best: str
    runner_up: str
    lead: F
    best_sd: F
    runner_up_sd: F
    paired_difference_sd: F
    lead_smaller_than_one_sd: bool


class Comparison(Contract):
    columns: tuple[str, ...]
    lower_is_better: tuple[str, ...]
    rows: tuple[ComparisonRow, ...]
    leads: tuple[LeadNote, ...]
    best_rule: str
    lead_rule: str


class FoldRun(Contract):
    fold: int
    train_rows: int
    calibration_rows: int
    test_rows: int
    test_defaults: int
    threshold: F
    youden_j: F
    metrics: ThresholdMetrics


class CrossValidation(Contract):
    design: str
    folds: dict[str, tuple[FoldRun, ...]]
    summary: dict[str, dict[str, Summary]]
    oof_predictions_file: str
    oof_predictions_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ThresholdedResult(Contract):
    threshold: F
    metrics: ThresholdMetrics


class ConfusionMatrix(Contract):
    model: str
    selection_rule: str
    split: str
    threshold: F
    threshold_source: str
    youden_j: F
    metrics: ThresholdMetrics
    footnote_model: str
    footnote_at_0_5: ThresholdedResult
    footnote: str


class RocCurve(Contract):
    name: str
    kind: Literal["shipped_model", "reference"]
    fpr: tuple[F, ...]
    tpr: tuple[F, ...]
    thresholds: tuple[F | None, ...]
    auc: F


class Roc(Contract):
    split: str
    rows: int
    defaults: int
    curves: tuple[RocCurve, ...]
    note: str


class Diagnosis(Contract):
    code: DiagnosisCode
    numbers: dict[str, F | int | bool | None]


class FitCurve(Contract):
    model: str
    x_label: str
    x: tuple[int, ...]
    train_log_loss: tuple[F, ...]
    validation_log_loss: tuple[F, ...]
    diagnosis: Diagnosis


class FitCurves(Contract):
    training_split: str
    validation_split: str
    probability_stage: str
    rules: dict[str, str]
    curves: tuple[FitCurve, ...]


class AblationSeed(Contract):
    seed: int
    threshold: F
    metrics: dict[str, F | None]


class AblationModel(Contract):
    per_seed: tuple[AblationSeed, ...]
    summary: dict[str, Summary]
    change_vs_full: dict[str, Change]


class AblationVariant(Contract):
    name: str
    description: str
    features: tuple[str, ...]
    window_days: int
    calibration: Literal["none", "sigmoid", "isotonic"]
    rows: int
    dropped_rows: int = 0
    dropped_by_feature: dict[str, int] = {}
    models: dict[str, AblationModel]


class AblationBlock(Contract):
    description: str
    metrics: tuple[str, ...]
    reference_variant: str
    variants: tuple[AblationVariant, ...]
    note: str = ""


class BeeswarmPoint(Contract):
    sample_id: str
    feature_value: F
    feature_value_percentile: F = Field(ge=0, le=1, description="Within-feature rank (average ties) / (n-1), for colour")
    shap_value: F


class WaterfallStep(Contract):
    feature: str
    feature_value: F
    shap_value: F
    start: F = Field(description="Margin before this step (base value + earlier steps)")
    end: F = Field(description="Margin after this step")


class Waterfall(Contract):
    which: Literal["highest_risk", "lowest_risk"]
    sample_id: str
    label: int
    calibrated_probability: F
    base_value: F
    steps: tuple[WaterfallStep, ...]
    target_value: F
    additivity_error: F


class GroupShare(Contract):
    group: str
    features: tuple[str, ...]
    shap_share: F
    logistic_abs_coefficient_share: F
    rule_weight: F
    rule_weight_share: F


class Explainability(Contract):
    model: str
    split: str
    rows: int
    explainer: dict[str, str]
    background_identity: str
    target: str
    mean_abs_shap: dict[str, F]
    mean_abs_shap_share: dict[str, F]
    beeswarm: dict[str, tuple[BeeswarmPoint, ...]]
    waterfalls: tuple[Waterfall, ...]
    additivity_error_max: F
    additivity_error_mean: F
    logistic_standardised_coefficients: dict[str, F]
    group_shares: tuple[GroupShare, ...]
    note: str


class CrossDatasetInfo(Contract):
    name: str
    dataset_id: str
    profile: str
    generator_seed: int
    rows: int
    default_rate: F
    generating_rule_auc: F = Field(description="Ceiling: latent_default_probability AUC over the whole dataset")


class CrossCell(Contract):
    train: str
    test: str
    evaluated_on: Literal["held_out_test_split", "whole_dataset"]
    test_rows: int
    models: dict[str, dict[str, Summary]]
    drop_vs_within: dict[str, dict[str, Change]] = Field(
        description="cross-dataset minus the same source models' within-dataset score, paired by seed; empty on the diagonal")
    generating_rule_auc: Summary


class CrossDataset(Contract):
    design: str
    caveat: str
    metrics: tuple[str, ...]
    datasets: tuple[CrossDatasetInfo, ...]
    cells: tuple[CrossCell, ...]
    overlap_check: str


class GateModel(Contract):
    expected_auc: F
    expected_brier: F
    recomputed_auc: F
    recomputed_brier: F
    matches_at_4dp: bool


class Gate(Contract):
    passed: bool
    rule: str
    models: dict[str, GateModel]


class EvaluationReport(SyntheticScoped):
    schema_version: Literal["agrogami.evaluation-report.v1"] = REPORT_SCHEMA
    title: str
    seeds: tuple[int, ...]
    positive_class: str
    primary_model: str
    conventions: dict[str, str]
    hyperparameters: dict[str, F | int | dict[str, F | int]]
    inputs_sha256: dict[str, str]
    runtime: dict[str, str]
    gate: Gate
    consistency_checks: dict[str, F]
    seeds_experiment: SeedsExperiment
    comparison: Comparison
    cross_validation: CrossValidation
    confusion_matrix: ConfusionMatrix
    roc: Roc
    fit_curves: FitCurves
    ablation: dict[str, AblationBlock]
    explainability: Explainability
    cross_dataset: CrossDataset | None = None


class OofRow(Contract):
    sample_id: str
    label: int
    probability: F
    fold: int


class OofPredictions(SyntheticScoped):
    schema_version: Literal["agrogami.oof-predictions.v1"] = OOF_SCHEMA
    design: str
    predictions: dict[str, tuple[OofRow, ...]]
