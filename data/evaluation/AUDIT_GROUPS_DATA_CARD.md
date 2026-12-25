# SYNTHETIC audit attributes — data card

**These attributes are invented.** They exist only to exercise the offline fairness audit
(`agrogami.fairness.metrics`). They are not demographic facts about anyone, are never model
features, and live only in `data/evaluation/audit_groups.json`, separate from the population and
the model inputs. Results built on them are *audit mechanics on synthetic audit attributes: not fairness evidence*; real-data fairness is awaiting data.

| Item | Value |
|---|---|
| Population | `SYNTHETIC-agrogami-population-synthetic-population-v1-seed20261016-n2000` (2000 borrowers) |
| Independent scenario | gender = female if u1 < 0.5 else male; area = rural if u2 < 0.5 else urban; u1, u2 independent uniform draws per borrower, unrelated to traits, features or labels. Seed `SeedSequence([20261016, 1])`. |
| Correlated scenario | P(area = rural) = 1 / (1 + exp(-(0.66 - stability) / 0.15)), using the latent stability trait and the label rule's own standardisation (mean 0.66, scale 0.15), coefficient 1 and no intercept, so P(rural) = 0.5 at mean stability; one uniform draw per borrower. Not tuned to any gap. Seed `SeedSequence([20261016, 2])`. |
| Predictions audited | oof_predictions.json (lightgbm; each borrower scored by a fold model that never saw them) |
| Threshold | Group-blind: each borrower is flagged at the Youden's-J threshold chosen on the calibration split of the fold that scored them (the report's operating-threshold rule). No per-group thresholds; no threshold is chosen on the scored rows. |
| Interval method | Equalised-odds gap = max(TPR gap, FPR gap) from fairness_metrics; 95% percentile interval over 2000 borrower resamples with replacement (numpy seed 0); replicates where a group lacks a class are skipped and counted. |

| Scenario | Attribute | Counts |
|---|---|---|
| independent | area | rural: 988, urban: 1012 |
| independent | gender | female: 986, male: 1014 |
| correlated | area | rural: 971, urban: 1029 |

Regenerate with `python scripts/audit_synthetic_fairness.py` after `python scripts/evaluate_models.py`.
