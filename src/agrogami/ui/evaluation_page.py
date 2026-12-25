"""'Fairness & Evaluation' page body: formats data/evaluation/report.json as served by the API.

Every number comes from the report; this module only chooses digits (3 decimals in tables and captions; the
report keeps full precision), labels and chart encodings. The one exception is the confusion-matrix row share,
which the chart itself computes from the report's four counts for display. Metric names, model names and digits
stay in Latin script in both languages. Chart colours are keyed on model ids, never on translated labels, so
they are identical in English and Bangla and in every chart.
"""
import json
from html import escape
from typing import NamedTuple
import altair as alt
import streamlit as st
from agrogami.ui.formatting import humanize
from agrogami.ui.i18n import t

METRIC_LABELS = {"accuracy": "Accuracy", "precision": "Precision", "recall": "Recall", "specificity": "Specificity",
                 "f1": "F1", "error_rate": "Error rate", "roc_auc": "ROC-AUC", "brier": "Brier", "ece": "ECE",
                 "log_loss": "Log loss", "mean_predicted_default_rate": "Mean predicted", "observed_default_rate": "Observed"}
MODEL_LABELS = {"logistic": "Logistic", "lightgbm": "LightGBM", "xgboost": "XGBoost"}
MODELS = tuple(MODEL_LABELS)
DIGITS = 3

# Fixed, colour-blind-safe colours keyed on ids (Okabe-Ito sky blue / orange / reddish purple, readable on
# light and dark themes); reference curves are grey.
COLORS = {"logistic": "#56B4E9", "lightgbm": "#E69F00", "xgboost": "#CC79A7", "generating_rule": "#7f7f7f",
          "random": "#c4c4c4"}
DASHES = {"logistic": [1, 0], "lightgbm": [1, 0], "xgboost": [1, 0], "generating_rule": [7, 4], "random": [2, 3]}
TRAINING_COLOR = "#00C2A0"  # bright teal: distinct from every model colour on light and dark themes
LABEL_LIGHT, LABEL_DARK = "#eaeaea", "#1b1b1b"
RAISES_COLOR, LOWERS_COLOR, NEUTRAL_COLOR = "#c0392b", "#2e86c1", "#9e9e9e"
# Streamlit stretches charts with autosize "fit": the height must also hold the title, axis and legend.
ROW, CHROME = 34, 130


def rows_height(rows: int, extra: int = 0) -> int:
    return ROW * rows + CHROME + extra

TABLE_CSS = ("<style>"
             ".agr-eval-table{overflow-x:auto;margin:.25rem 0 1rem 0}"
             ".agr-eval-table table{border-collapse:collapse;font-size:.82rem;width:auto}"
             ".agr-eval-table th,.agr-eval-table td{padding:.28rem .5rem;text-align:right;vertical-align:top;"
             "border-bottom:1px solid rgba(128,128,128,.25)}"
             ".agr-eval-table th{font-weight:600;white-space:normal;vertical-align:bottom}"
             ".agr-eval-table th.group{text-align:center;border-bottom:1px solid rgba(128,128,128,.5)}"
             ".agr-eval-table td{white-space:nowrap;font-variant-numeric:tabular-nums}"
             ".agr-eval-table th:first-child,.agr-eval-table td:first-child{text-align:left;white-space:normal;"
             "min-width:7rem}"
             ".agr-eval-table td.wrap{white-space:normal;text-align:left}"
             ".agr-eval-table td.best{font-weight:700;background:rgba(230,159,0,.22)}"
             ".agr-eval-table tr.summary td{font-weight:600;border-top:2px solid rgba(128,128,128,.45)}"
             ".agr-eval-table .ci{opacity:.75;font-size:.92em}"
             "</style>")


class Cell(NamedTuple):
    text: str
    best: bool = False
    html: bool = False
    wrap: bool = False


def pm(summary: dict | None, digits: int = DIGITS) -> str:
    if not summary or summary.get("mean") is None:
        return "n/a"
    if summary.get("sd") is None:
        return f"{summary['mean']:.{digits}f}"
    return f"{summary['mean']:.{digits}f} ± {summary['sd']:.{digits}f}"


def num(value, digits: int = DIGITS, signed: bool = False) -> str:
    if value is None:
        return "n/a"
    return f"{value:+.{digits}f}" if signed else f"{value:.{digits}f}"


def label_color() -> str:
    """Value-label colour for text drawn on the chart background: light on the dark theme."""
    try:
        dark = getattr(st.context.theme, "type", None) == "dark"
    except Exception:  # no Streamlit session (unit tests, tooling)
        dark = False
    return LABEL_LIGHT if dark else LABEL_DARK


def model_label(name: str) -> str:
    return MODEL_LABELS.get(name, name)


def feature_label(name: str) -> str:
    """The same readable labels as the Explanation page."""
    return humanize(name)


def _th(cell) -> str:
    text, span = cell if isinstance(cell, tuple) else (cell, 1)
    if span > 1:
        return f'<th colspan="{span}" class="group">{escape(str(text))}</th>'
    return f"<th>{escape(str(text))}</th>"


def _td(cell) -> str:
    cell = cell if isinstance(cell, Cell) else Cell(str(cell))
    body = cell.text if cell.html else escape(cell.text)
    classes = " ".join(name for name, on in (("best", cell.best), ("wrap", cell.wrap)) if on)
    if cell.best:
        body = f"<strong>{body}</strong>"
    return f'<td class="{classes}">{body}</td>' if classes else f"<td>{body}</td>"


def html_table(headers: list[list], rows: list[list], summary_rows: frozenset[int] = frozenset()) -> str:
    """One-line HTML table: values never wrap (so 'mean ± sd' stays on one line); wide tables scroll inside
    their own box instead of the page."""
    head = "".join("<tr>" + "".join(map(_th, row)) + "</tr>" for row in headers)
    body = "".join(('<tr class="summary">' if i in summary_rows else "<tr>") + "".join(map(_td, row)) + "</tr>"
                   for i, row in enumerate(rows))
    return f'<div class="agr-eval-table"><table><thead>{head}</thead><tbody>{body}</tbody></table></div>'


def show_table(headers: list[list], rows: list[list], summary_rows: frozenset[int] = frozenset()) -> None:
    st.markdown(html_table(headers, rows, summary_rows), unsafe_allow_html=True)


def legend_labels(labels: dict[str, str]) -> str:
    """Vega expression that shows translated labels for id-keyed legends."""
    expression = "datum.label"
    for key, text in reversed(labels.items()):
        expression = f"datum.label === {json.dumps(key)} ? {json.dumps(text)} : ({expression})"
    return expression


def id_legend(labels: dict[str, str], **kwargs) -> alt.Legend:
    return alt.Legend(title=None, orient="bottom", labelExpr=legend_labels(labels), labelLimit=0, **kwargs)


# ---------------------------------------------------------------- section 1

def comparison_section(report: dict) -> None:
    comp = report["comparison"]
    st.subheader(t("eval.s1"))
    st.caption(t("eval.comparison_caption", n=len(report["seeds"])))
    by_name = {row["name"]: row for row in comp["rows"]}
    models = [row["name"] for row in comp["rows"] if row["kind"] == "model"]
    references = [row["name"] for row in comp["rows"] if row["kind"] == "reference"]
    headers = [["", (t("eval.models_header"), len(models)), (t("eval.reference_header"), len(references))],
               [t("eval.col.metric")] + [model_label(m) for m in models] + [t("eval.ref." + r) for r in references]]
    rows = [[METRIC_LABELS[metric]]
            + [Cell(pm(by_name[m]["metrics"][metric]), best=metric in by_name[m]["best_in"]) for m in models]
            + [pm(by_name[r]["metrics"][metric]) for r in references]
            for metric in comp["columns"]]
    show_table(headers, rows)
    close = [t("eval.lead_item", metric=METRIC_LABELS[lead["metric"]], best=model_label(lead["best"]),
               runner=model_label(lead["runner_up"]), lead=num(lead["lead"]))
             for lead in comp["leads"] if lead["lead_smaller_than_one_sd"]]
    st.info(t("eval.lead_heading") + "\n\n" + "\n".join(f"- {item}" for item in close) if close else t("eval.lead_none"))
    cm = report["confusion_matrix"]
    half = cm["footnote_at_0_5"]["metrics"]
    st.caption(t("eval.footnote_half", model=model_label(cm["footnote_model"]), share=f"{half['flagged_share']:.1%}",
                 tp=half["confusion"]["tp"], fp=half["confusion"]["fp"], recall=num(half["recall"])))


# ---------------------------------------------------------------- section 2

def confusion_section(report: dict) -> None:
    cm = report["confusion_matrix"]
    k = cm["metrics"]["confusion"]
    st.markdown("#### " + t("eval.cm_title", model=model_label(cm["model"]), threshold=num(cm["threshold"])))
    st.caption(t("eval.cm_selection"))
    flagged, not_flagged = t("eval.cm.flagged"), t("eval.cm.not_flagged")
    defaulted, repaid = t("eval.cm.actual_default"), t("eval.cm.actual_repaid")
    cells = [{"actual": defaulted, "decision": flagged, "code": "TP", "count": k["tp"]},
             {"actual": defaulted, "decision": not_flagged, "code": "FN", "count": k["fn"]},
             {"actual": repaid, "decision": flagged, "code": "FP", "count": k["fp"]},
             {"actual": repaid, "decision": not_flagged, "code": "TN", "count": k["tn"]}]
    top = max(c["count"] for c in cells)
    base = alt.Chart(alt.Data(values=cells)).transform_joinaggregate(row_total="sum(count)", groupby=["actual"]
        ).transform_calculate(share="datum.count / datum.row_total", count_text="datum.code + ' ' + datum.count",
                              share_text="format(datum.count / datum.row_total, '.1%')").encode(
        x=alt.X("decision:N", sort=[flagged, not_flagged], title=t("eval.axis.decision"),
                axis=alt.Axis(orient="top", labelAngle=0, labelLimit=0)),
        y=alt.Y("actual:N", sort=[defaulted, repaid], title=t("eval.axis.actual"), axis=alt.Axis(labelLimit=0)))
    light = f"datum.count > {top * 0.55}"
    chart = alt.layer(
        base.mark_rect(stroke="white", strokeWidth=2).encode(
            color=alt.Color("count:Q", scale=alt.Scale(scheme="blues", domain=[0, top]), legend=None),
            tooltip=["code:N", "count:Q", alt.Tooltip("share:Q", format=".1%")]),
        base.mark_text(fontSize=18, fontWeight="bold", dy=-10).encode(
            text="count_text:N", color=alt.condition(light, alt.value("white"), alt.value("#1b1b1b"))),
        base.mark_text(fontSize=13, dy=12).encode(
            text="share_text:N", color=alt.condition(light, alt.value("white"), alt.value("#1b1b1b"))),
    ).properties(height=260)
    st.altair_chart(chart, width="stretch")
    st.caption(t("eval.cm_cells"))
    m = cm["metrics"]
    st.caption(" · ".join(f"{METRIC_LABELS[name]} {num(m[name])}"
                          for name in ("recall", "specificity", "precision", "f1", "accuracy")))


def roc_section(report: dict) -> None:
    st.markdown("#### " + t("eval.roc_title"))
    points, labels = [], {}
    for curve in report["roc"]["curves"]:
        key = curve["name"]
        name = model_label(key) if curve["kind"] == "shipped_model" else t("eval.ref.generating_rule")
        labels[key] = f"{name} (AUC {curve['auc']:.{DIGITS}f})"
        points += [{"fpr": x, "tpr": y, "key": key, "order": i} for i, (x, y) in enumerate(zip(curve["fpr"], curve["tpr"]))]
    labels["random"] = t("eval.roc_random")
    diagonal = [{"fpr": 0.0, "tpr": 0.0, "key": "random", "order": 0}, {"fpr": 1.0, "tpr": 1.0, "key": "random", "order": 1}]
    keys = list(labels)
    legend = id_legend(labels, columns=2, symbolType="stroke", symbolStrokeWidth=2.5, symbolSize=300)
    encoding = dict(
        x=alt.X("fpr:Q", title=t("eval.axis.fpr"), scale=alt.Scale(domain=[0, 1])),
        y=alt.Y("tpr:Q", title=t("eval.axis.tpr"), scale=alt.Scale(domain=[0, 1])),
        color=alt.Color("key:N", scale=alt.Scale(domain=keys, range=[COLORS[k] for k in keys]), legend=legend),
        strokeDash=alt.StrokeDash("key:N", scale=alt.Scale(domain=keys, range=[DASHES[k] for k in keys]), legend=legend),
        order="order:Q")
    lines = alt.Chart(alt.Data(values=points)).mark_line(interpolate="step-after", strokeWidth=2).encode(**encoding)
    chance = alt.Chart(alt.Data(values=diagonal)).mark_line(strokeWidth=1.5).encode(**encoding)
    st.altair_chart((lines + chance).properties(height=520), width="stretch")


def diagnosis_sentence(curve: dict) -> str:
    n, code = curve["diagnosis"]["numbers"], curve["diagnosis"]["code"]
    kind = "logistic" if curve["model"] == "logistic" else "boosting"
    # Percentages keep two decimals: the diagnosis rules compare them against 0.1% and 1% cut-offs.
    if kind == "boosting":
        return t(f"eval.diag.boosting.{code}", model=model_label(curve["model"]), best=n["best_round"],
                 rise=f"{n['relative_rise_above_min']:.2%}", fall=f"{n['relative_fall_over_last_10pct']:.2%}")
    return t(f"eval.diag.logistic.{code}", model=model_label(curve["model"]), gap=f"{n['relative_gap']:.2%}",
             excess=f"{n['relative_excess_over_best_tree']:+.2%}")


def fit_section(report: dict) -> None:
    st.markdown("#### " + t("eval.fit_title"))
    for curve in report["fit_curves"]["curves"]:
        model = curve["model"]
        values = ([{"x": x, "loss": v, "split": "train"} for x, v in zip(curve["x"], curve["train_log_loss"])]
                  + [{"x": x, "loss": v, "split": "validation"} for x, v in zip(curve["x"], curve["validation_log_loss"])])
        labels = {"train": t("eval.fit_train"), "validation": t("eval.fit_validation")}
        legend = id_legend(labels, symbolType="stroke", symbolStrokeWidth=2.5, symbolSize=300)
        axis = t("eval.axis.rows") if model == "logistic" else t("eval.axis.round")
        chart = alt.Chart(alt.Data(values=values)).mark_line(point=model == "logistic", strokeWidth=2).encode(
            x=alt.X("x:Q", title=axis),
            y=alt.Y("loss:Q", title=t("eval.axis.log_loss"), scale=alt.Scale(zero=False)),
            color=alt.Color("split:N", scale=alt.Scale(domain=["train", "validation"], range=[TRAINING_COLOR, COLORS[model]]),
                            legend=legend),
            strokeDash=alt.StrokeDash("split:N", scale=alt.Scale(domain=["train", "validation"], range=[[1, 0], [7, 4]]),
                                      legend=legend),
            tooltip=[alt.Tooltip("x:Q", title=axis), alt.Tooltip("loss:Q", format=".4f", title=t("eval.axis.log_loss"))],
        ).properties(title=model_label(model), height=380)
        st.altair_chart(chart, width="stretch")
        st.caption(diagnosis_sentence(curve))
    with st.expander(t("eval.fit_rules"), expanded=False):
        for rule in report["fit_curves"]["rules"].values():
            st.caption(rule)
        st.caption(t("eval.fit_stage"))


def ablation_section(report: dict) -> None:
    st.markdown("#### " + t("eval.ablation_title"))
    for key, block in report["ablation"].items():
        st.markdown("**" + t(f"eval.ablation.{key}") + "**")
        variants = block["variants"]
        lgbm = lambda variant: variant["models"]["lightgbm"]
        cell = lambda variant, m: [pm(lgbm(variant)["summary"][m]),
                                   num(lgbm(variant)["change_vs_full"][m]["mean_change"], signed=True)]
        if len(block["metrics"]) <= 3:  # variants as rows
            headers = [[""] + [(METRIC_LABELS[m], 2) for m in block["metrics"]] + ([""] if key == "history_window" else []),
                       [t("eval.col.variant")] + [t("eval.col.mean_sd"), t("eval.col.change")] * len(block["metrics"])
                       + ([t("eval.col.rows")] if key == "history_window" else [])]
            rows = []
            for variant in variants:
                row = [t(f"eval.variant.{variant['name']}")] + [c for m in block["metrics"] for c in cell(variant, m)]
                if key == "history_window":
                    row.append(Cell(t("eval.ablation_rows", rows=variant["rows"], dropped=variant["dropped_rows"]), wrap=True))
                rows.append(row)
        else:  # many metrics: metrics as rows, so the table stays narrow
            headers = [[""] + [(t(f"eval.variant.{v['name']}"), 2) for v in variants],
                       [t("eval.col.metric")] + [t("eval.col.mean_sd"), t("eval.col.change")] * len(variants)]
            rows = [[METRIC_LABELS[m]] + [c for v in variants for c in cell(v, m)] for m in block["metrics"]]
        show_table(headers, rows)
    st.caption(t("eval.ablation_note"))


PER_RUN_METRICS = ("roc_auc", "brier", "f1", "recall", "specificity", "precision", "accuracy", "error_rate")


def per_run_table(runs: list[dict], label_key: str, label_field: str, totals: dict) -> None:
    headers = [[t("eval.col.metric")] + [f"{t(label_key)} {run[label_field]}" for run in runs] + [t("eval.col.mean_sd")]]
    rows = [[t("eval.col.threshold")] + [num(run["threshold"]) for run in runs]
            + [pm(totals["threshold"]) if "threshold" in totals else "—"]]
    rows += [[METRIC_LABELS[m]] + [num(run["metrics"][m]) for run in runs] + [pm(totals[m])]
             for m in PER_RUN_METRICS]
    show_table(headers, rows)


def seeds_and_folds_section(report: dict) -> None:
    st.markdown("#### " + t("eval.seeds_title"))
    st.caption(t("eval.seeds_caption"))
    series = report["seeds_experiment"]["models"]
    for tab, model in zip(st.tabs([model_label(m) for m in MODELS]), MODELS):
        with tab:
            per_run_table(series[model]["per_seed"], "eval.col.seed", "seed", series[model]["summary"])
    st.markdown("#### " + t("eval.folds_title"))
    st.caption(t("eval.folds_caption"))
    cv = report["cross_validation"]
    for tab, model in zip(st.tabs([model_label(m) for m in MODELS]), MODELS):
        with tab:
            per_run_table(cv["folds"][model], "eval.col.fold", "fold", cv["summary"][model])


# ---------------------------------------------------------------- section 3

def cross_dataset_section(report: dict) -> None:
    st.markdown("#### " + t("eval.cross_title"))
    cross = report.get("cross_dataset")
    if not cross:
        st.info(t("eval.cross_not_run"))
        return
    st.warning(t("eval.cross_caveat"))
    for d in cross["datasets"]:
        st.caption(t("eval.cross_dataset_line", name=d["name"], profile=d["profile"], rows=d["rows"],
                     rate=f"{d['default_rate']:.1%}", auc=num(d["generating_rule_auc"]), dataset=d["dataset_id"]))
    names = [d["name"] for d in cross["datasets"]]
    rule_auc = {d["name"]: d["generating_rule_auc"] for d in cross["datasets"]}
    cells = {(c["train"], c["test"]): c for c in cross["cells"]}
    st.caption(t("eval.cross_axes"))
    model = st.segmented_control(t("eval.col.model"), MODELS, format_func=model_label, default="lightgbm",
                                 key="cross_model") or "lightgbm"
    header = [[t("eval.cross_train_test")] + names]
    for metric in ("roc_auc", "f1", "recall", "brier"):
        st.markdown(f"**{METRIC_LABELS[metric]}**")
        show_table(header, [[a] + [pm(cells[(a, b)]["models"][model][metric]) for b in names] for a in names])
    st.markdown("**" + t("eval.cross_predicted") + "**")
    show_table([[t("eval.cross_train_test")] + [(b, 2) for b in names],
                [""] + [t("eval.col.predicted"), t("eval.col.observed")] * len(names)],
               [[a] + [value for b in names for value in (
                   num(cells[(a, b)]["models"][model]["mean_predicted_default_rate"]["mean"]),
                   num(cells[(a, b)]["models"][model]["observed_default_rate"]["mean"]))] for a in names])
    st.markdown("**" + t("eval.cross_drop") + "**")
    show_table(header, [[a] + [
        "—" if a == b else f"{num(cells[(a, b)]['drop_vs_within'][model]['roc_auc']['mean_change'], signed=True)} "
                           f"(± {num(cells[(a, b)]['drop_vs_within'][model]['roc_auc']['paired_sd'])})"
        for b in names] for a in names])
    st.markdown("**" + t("eval.cross_ceiling") + "**")
    show_table(header, [[a] + [pm(cells[(a, b)]["generating_rule_auc"]) for b in names] for a in names])
    bars = [{"source": a, "test": b, "kind": "within" if a == b else "other",
             "auc": cells[(a, b)]["models"][model]["roc_auc"]["mean"], "sd": cells[(a, b)]["models"][model]["roc_auc"]["sd"],
             "rule": rule_auc[b], "auc_text": num(cells[(a, b)]["models"][model]["roc_auc"]["mean"])}
            for a in names for b in names]
    kinds = {"within": t("eval.cross_within"), "other": t("eval.cross_other")}
    y = alt.Y("auc:Q", title="ROC-AUC", scale=alt.Scale(domain=[0.5, 1.0], clamp=True),
              axis=alt.Axis(values=[0.5, 0.6, 0.7, 0.8, 0.9, 1.0], format=".1f"))
    # Grouped bars (training source on x, test dataset as the offset) instead of facets, so the chart stretches to
    # the column width and never pushes the page sideways on narrow screens.
    x = alt.X("source:N", title=t("eval.axis.train_source"), sort=names, axis=alt.Axis(labelAngle=0))
    offset = alt.XOffset("test:N", sort=names)
    chart = alt.layer(
        alt.Chart().mark_bar(color=COLORS[model], clip=True).encode(
            x=x, xOffset=offset, y=y, y2=alt.datum(0.5),
            opacity=alt.Opacity("kind:N", scale=alt.Scale(domain=list(kinds), range=[1.0, 0.5]), legend=id_legend(kinds)),
            tooltip=[alt.Tooltip("source:N", title=t("eval.axis.train_source")),
                     alt.Tooltip("test:N", title=t("eval.axis.test_dataset")), alt.Tooltip("auc:Q", format=".3f"),
                     alt.Tooltip("sd:Q", format=".3f"), alt.Tooltip("rule:Q", format=".3f", title=t("eval.ref.generating_rule"))]),
        alt.Chart().transform_calculate(rule_low="datum.rule - 0.004").mark_bar(color=COLORS["generating_rule"]).encode(
            x=x, xOffset=offset, y=alt.Y("rule_low:Q"), y2="rule:Q"),  # a bar-wide grey tick at the ceiling
        alt.Chart().mark_text(dy=-4, baseline="bottom", fontSize=11, color=label_color()).encode(x=x, xOffset=offset, y=alt.Y("auc:Q"),
                                                                          text="auc_text:N"),
        alt.Chart().mark_text(dy=-4, baseline="bottom", fontSize=11, fontWeight="bold").encode(
            x=x, xOffset=offset, y=alt.datum(0.5), text="test:N"),
        data=alt.Data(values=bars),
    ).properties(height=440, title=alt.TitleParams(t("eval.cross_chart", model=model_label(model)), limit=0))
    st.altair_chart(chart, width="stretch")
    st.caption(t("eval.cross_bar_labels") + " " + t("eval.cross_rule_tick"))


def explainability_section(report: dict) -> None:
    e = report["explainability"]
    st.markdown("#### " + t("eval.explain_title"))
    st.caption(t("eval.explain_caption", rows=e["rows"], used=e["explainer"].get("background_rows_used", "?"),
                 supplied=e["explainer"].get("background_rows_supplied", "?"), error=f"{e['additivity_error_max']:.1e}"))
    axis = alt.Axis(labelLimit=0, labelPadding=6)
    order = [feature_label(f) for f in sorted(e["mean_abs_shap"], key=e["mean_abs_shap"].get, reverse=True)]
    bars = [{"feature": feature_label(f), "value": v} for f, v in e["mean_abs_shap"].items()]
    st.altair_chart(alt.Chart(alt.Data(values=bars)).mark_bar(color=COLORS["lightgbm"]).encode(
        x=alt.X("value:Q", title="mean |SHAP|"), y=alt.Y("feature:N", sort=order, title=None, axis=axis),
        tooltip=["feature:N", alt.Tooltip("value:Q", format=".3f")]).properties(
        title=t("eval.shap_title"), height=rows_height(len(bars))), width="stretch")
    points = [{"feature": feature_label(f), "shap": p["shap_value"], "percentile": p["feature_value_percentile"],
               "value": p["feature_value"], "sample": p["sample_id"]} for f, pts in e["beeswarm"].items() for p in pts]
    st.altair_chart(alt.Chart(alt.Data(values=points)).mark_circle(size=14, opacity=0.7).encode(
        x=alt.X("shap:Q", title=t("eval.axis.shap")), y=alt.Y("feature:N", sort=order, title=None, axis=axis),
        yOffset=alt.YOffset("jitter:Q"),
        color=alt.Color("percentile:Q", title=t("eval.feature_value_pct"), scale=alt.Scale(scheme="redblue", reverse=True),
                        legend=alt.Legend(orient="bottom", titleLimit=0, gradientLength=260)),
        tooltip=["sample:N", "feature:N", alt.Tooltip("value:Q", format=",.3f"), alt.Tooltip("shap:Q", format=".3f")]
    ).transform_calculate(jitter="random()").properties(title=t("eval.beeswarm_title"), height=rows_height(len(order), 160)),
        width="stretch")
    directions = {"raises": t("eval.raises"), "lowers": t("eval.lowers"), "none": t("explain.no_effect")}
    for w in e["waterfalls"]:
        steps = [{"feature": feature_label(s["feature"]), "start": s["start"], "end": s["end"], "shap": s["shap_value"],
                  "value": s["feature_value"], "shap_text": num(s["shap_value"], signed=True),
                  "right": max(s["start"], s["end"]),
                  "direction": "raises" if s["shap_value"] > 0 else "lowers" if s["shap_value"] < 0 else "none"}
                 for s in w["steps"]]
        features = [s["feature"] for s in steps]
        y = alt.Y("feature:N", sort=features, scale=alt.Scale(domain=features), title=None, axis=axis)
        chart = alt.layer(
            alt.Chart().mark_bar().encode(
                y=y, x=alt.X("start:Q", title=t("eval.axis.margin"), scale=alt.Scale(zero=False)), x2="end:Q",
                color=alt.Color("direction:N", scale=alt.Scale(domain=list(directions),
                                                               range=[RAISES_COLOR, LOWERS_COLOR, NEUTRAL_COLOR]),
                                legend=id_legend(directions)),
                tooltip=["feature:N", alt.Tooltip("value:Q", format=",.3f"), alt.Tooltip("shap:Q", format="+.3f")]),
            alt.Chart().mark_tick(color=NEUTRAL_COLOR, thickness=2).encode(y=y, x="start:Q"),
            alt.Chart().mark_text(align="left", dx=4, fontSize=11, color=label_color()).encode(y=y, x="right:Q", text="shap_text:N"),
            data=alt.Data(values=steps),
        ).properties(title=alt.TitleParams(t(f"eval.waterfall.{w['which']}", id=w["sample_id"]), limit=0),
                     height=rows_height(len(steps), 50))
        st.altair_chart(chart, width="stretch")
        st.caption(t("eval.waterfall_caption", base=num(w["base_value"]), target=num(w["target_value"], signed=True),
                     p=num(w["calibrated_probability"]), label=w["label"]))
    coefficients = [{"feature": feature_label(f), "coefficient": c} for f, c in e["logistic_standardised_coefficients"].items()]
    st.altair_chart(alt.Chart(alt.Data(values=coefficients)).mark_bar().encode(
        x=alt.X("coefficient:Q", title=t("eval.coef_axis")), y=alt.Y("feature:N", sort="-x", title=None, axis=axis),
        color=alt.condition("datum.coefficient > 0", alt.value(RAISES_COLOR), alt.value(LOWERS_COLOR)),
        tooltip=["feature:N", alt.Tooltip("coefficient:Q", format="+.3f")]).properties(
        title=alt.TitleParams(t("eval.coef_title"), limit=0), height=rows_height(len(coefficients))), width="stretch")
    st.markdown("**" + t("eval.groups_title") + "**")
    measures = {"shap": t("eval.share.shap"), "logistic": t("eval.share.logistic"), "rule": t("eval.share.rule")}
    measure_colors = [COLORS["lightgbm"], COLORS["logistic"], COLORS["generating_rule"]]
    shares = [{"group": t(f"eval.group.{g['group']}"), "measure": key, "share": g[field]}
              for g in e["group_shares"]
              for key, field in (("shap", "shap_share"), ("logistic", "logistic_abs_coefficient_share"),
                                 ("rule", "rule_weight_share"))]
    st.altair_chart(alt.Chart(alt.Data(values=shares)).mark_bar().encode(
        x=alt.X("group:N", title=None, axis=alt.Axis(labelAngle=0, labelLimit=0)),
        xOffset=alt.XOffset("measure:N", sort=list(measures)),
        y=alt.Y("share:Q", title=t("eval.axis.share"), axis=alt.Axis(format="%")),
        color=alt.Color("measure:N", scale=alt.Scale(domain=list(measures), range=measure_colors),
                        legend=id_legend(measures, direction="vertical")),
        tooltip=["group:N", "measure:N", alt.Tooltip("share:Q", format=".1%")]).properties(height=400),
        width="stretch")
    show_table([[t("eval.col.group"), t("eval.col.features"), measures["shap"], measures["logistic"], measures["rule"]]],
               [[t(f"eval.group.{g['group']}"), Cell(", ".join(map(feature_label, g["features"])), wrap=True),
                 f"{g['shap_share']:.1%}", f"{g['logistic_abs_coefficient_share']:.1%}",
                 f"{g['rule_weight_share']:.1%} ({g['rule_weight']})"] for g in e["group_shares"]])
    st.caption(t("eval.groups_note"))
    st.caption(t("eval.shap_note"))


def render(report: dict) -> None:
    """The synthetic-data notice itself is merged into the page's single notice box (app.py)."""
    st.markdown(TABLE_CSS, unsafe_allow_html=True)
    st.caption(t("eval.dataset", dataset=report["dataset_id"], scope=report["scope"],
                 seeds=", ".join(map(str, report["seeds"]))))
    st.caption(t("eval.report_caveat"))
    comparison_section(report)
    st.subheader(t("eval.s2"))
    confusion_section(report)
    roc_section(report)
    fit_section(report)
    ablation_section(report)
    seeds_and_folds_section(report)
    st.subheader(t("eval.s3"))
    cross_dataset_section(report)
    explainability_section(report)


# ---------------------------------------------------------------- reviewer-only synthetic audit

def _rate_cell(r: dict) -> Cell:
    if r["value"] is None:
        return Cell("n/a")
    low, high = r["wilson_95"]
    return Cell(f"{r['value']:.{DIGITS}f}<br><span class=\"ci\">[{low:.{DIGITS}f}, {high:.{DIGITS}f}]</span>", html=True)


def fairness_audit_section(audit: dict | None, restricted: bool) -> None:
    st.subheader(t("audit_syn.title"))
    st.info(t("audit_syn.real_data"))
    if restricted:
        st.caption(t("audit_syn.restricted"))
        return
    if audit is None:
        st.caption(t("audit_syn.not_run"))
        return
    st.markdown(TABLE_CSS, unsafe_allow_html=True)
    st.warning(t("audit_syn.label"))
    st.caption(t("audit_syn.threshold", model=model_label(audit["model"]),
                 thresholds=", ".join(f"{k}: {v:.{DIGITS}f}" for k, v in audit["fold_thresholds"].items())))
    for scenario in audit["scenarios"]:
        st.markdown("**" + t(f"audit_syn.scenario.{scenario['scenario']}") + "**")
        st.caption(t(f"audit_syn.rule.{scenario['scenario']}"))
        bars = []
        for a in scenario["attributes"]:
            attribute = t(f"audit_syn.attribute.{a['attribute']}")
            rows = []
            for g in a["groups"]:
                group = t(f"audit_syn.group.{g['group']}")
                rows.append([group, str(g["count"]), _rate_cell(g["default_rate"]), _rate_cell(g["flagged_rate"]),
                             _rate_cell(g["tpr"]), _rate_cell(g["fpr"]), num(g["mean_predicted_default_rate"]),
                             num(g["observed_default_rate"])])
                for key, label in (("default_rate", t("audit_syn.col.default_rate")), ("flagged_rate", t("audit_syn.col.flagged")),
                                   ("tpr", "TPR"), ("fpr", "FPR")):
                    r = g[key]
                    if r["value"] is not None:
                        bars.append({"attribute": attribute, "group": group, "measure": label, "value": r["value"],
                                     "low": r["wilson_95"][0], "high": r["wilson_95"][1]})
            st.markdown(f"*{attribute}*")
            show_table([[t("audit_syn.col.group"), "n", t("audit_syn.col.default_rate"), t("audit_syn.col.flagged"), "TPR",
                         "FPR", t("eval.col.predicted"), t("eval.col.observed")]], rows)
            ci = a["equalized_odds_bootstrap_95"]
            if a["equalized_odds_difference"] is not None and ci:
                st.caption(t("audit_syn.eo", gap=num(a["equalized_odds_difference"]), low=num(ci[0]), high=num(ci[1]),
                             n=a["bootstrap_replicates_used"]))
        # One stretched chart per attribute (no fixed-width facets), so narrow screens never scroll sideways.
        for attribute in dict.fromkeys(bar["attribute"] for bar in bars):
            base = alt.Chart(alt.Data(values=[bar for bar in bars if bar["attribute"] == attribute]))
            x, offset = alt.X("group:N", title=None, axis=alt.Axis(labelAngle=0)), alt.XOffset("measure:N")
            chart = alt.layer(
                base.mark_bar().encode(x=x, xOffset=offset, y=alt.Y("value:Q", title=t("audit_syn.axis.rate"),
                                                                     scale=alt.Scale(domain=[0, 1])),
                                       color=alt.Color("measure:N", title=None,
                                                       legend=alt.Legend(orient="bottom", labelLimit=0)),
                                       tooltip=["group:N", "measure:N", alt.Tooltip("value:Q", format=".3f"),
                                                alt.Tooltip("low:Q", format=".3f"), alt.Tooltip("high:Q", format=".3f")]),
                base.mark_rule(color="black").encode(x=x, xOffset=offset, y="low:Q", y2="high:Q"),
            ).properties(height=320, title=attribute)
            st.altair_chart(chart, width="stretch")
    st.caption(t("audit_syn.ci_note"))
