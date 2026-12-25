"""Display rules of the synthetic evaluation page: fixed id-keyed colours, 3-decimal tables, readable feature labels."""
import json
from pathlib import Path
from unittest.mock import MagicMock
import pytest
from agrogami.ui import evaluation_page as page
from agrogami.ui import i18n

REPORT = Path("data/evaluation/report.json")


def _render(monkeypatch, language, section, report):
    monkeypatch.setattr(i18n, "current_language", lambda: language)
    fake = MagicMock()
    fake.segmented_control.return_value = "lightgbm"
    fake.tabs.side_effect = lambda labels: [MagicMock() for _ in labels]
    monkeypatch.setattr(page, "st", fake)
    section(report)
    charts = [call.args[0].to_dict() for call in fake.altair_chart.call_args_list]
    markdown = "\n".join(str(call.args[0]) for call in fake.markdown.call_args_list)
    return charts, markdown


def _scales(spec, channel):
    found = []
    def walk(node):
        if isinstance(node, dict):
            encoding = node.get("encoding", {})
            if channel in encoding and "scale" in encoding[channel]:
                found.append(encoding[channel]["scale"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    walk(spec)
    return found


def test_html_table_keeps_values_on_one_line_and_marks_best():
    html = page.html_table([["Metric", ("Models", 2)]], [["ROC-AUC", page.Cell("0.700 ± 0.028", best=True), "0.699"]])
    assert '<th colspan="2" class="group">Models</th>' in html
    assert '<td class="best"><strong>0.700 ± 0.028</strong></td>' in html
    assert "white-space:nowrap" in page.TABLE_CSS and "overflow-x:auto" in page.TABLE_CSS
    assert page.html_table([["<x>"]], [["a&b"]]).count("&lt;x&gt;") == 1  # text is escaped


def test_three_decimals():
    assert page.pm({"mean": 0.70201, "sd": 0.02771}) == "0.702 ± 0.028"
    assert page.num(-0.01234, signed=True) == "-0.012" and page.num(None) == "n/a"


@pytest.mark.skipif(not REPORT.is_file(), reason="needs the generated synthetic evaluation report")
def test_colours_are_keyed_on_model_ids_and_identical_in_both_languages(monkeypatch):
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    specs = {}
    for language in ("en", "bn"):
        roc, _ = _render(monkeypatch, language, page.roc_section, report)
        fit, _ = _render(monkeypatch, language, page.fit_section, report)
        specs[language] = (roc, fit)
        (roc_spec,) = roc
        colour = _scales(roc_spec, "color")[0]
        assert colour["domain"] == ["logistic", "lightgbm", "xgboost", "generating_rule", "random"]
        assert colour["range"] == [page.COLORS[k] for k in colour["domain"]]
        dash = _scales(roc_spec, "strokeDash")[0]
        assert dash["range"][3] == page.DASHES["generating_rule"] and dash["range"][4] == page.DASHES["random"]
        assert len(fit) == 3  # one full-width chart per model
        for chart, model in zip(fit, ("logistic", "lightgbm", "xgboost")):
            split = _scales(chart, "color")[0]
            assert split["domain"] == ["train", "validation"] and split["range"][1] == page.COLORS[model]
            assert _scales(chart, "strokeDash")[0]["range"] == [[1, 0], [7, 4]]
    strip = lambda charts: [_scales(c, "color") for c in charts]
    assert strip(specs["en"][0]) == strip(specs["bn"][0]) and strip(specs["en"][1]) == strip(specs["bn"][1])


@pytest.mark.skipif(not REPORT.is_file(), reason="needs the generated synthetic evaluation report")
def test_explainability_uses_explanation_page_labels_and_all_waterfall_steps(monkeypatch):
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    for language in ("en", "bn"):
        charts, markdown = _render(monkeypatch, language, page.explainability_section, report)
        text = json.dumps(charts, ensure_ascii=False)
        assert i18n.t("label.payment_punctuality", language) in text
        assert "payment_punctuality" not in text  # no raw feature ids
        waterfalls = [c for c in charts if "shap_text" in json.dumps(c.get("data", {}))]
        assert len(waterfalls) == 2
        for chart in waterfalls:
            assert len(chart["data"]["values"]) == 7
            assert len(chart["layer"][0]["encoding"]["y"]["scale"]["domain"]) == 7


@pytest.mark.skipif(not REPORT.is_file(), reason="needs the generated synthetic evaluation report")
def test_cross_dataset_chart_axis_and_rule_ticks(monkeypatch):
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    charts, markdown = _render(monkeypatch, "en", page.cross_dataset_section, report)
    (chart,) = charts
    layers = chart["layer"]  # grouped bars that stretch to the column, not fixed-width facets
    assert layers[0]["encoding"]["y"]["scale"]["domain"] == [0.5, 1.0]
    assert layers[0]["encoding"]["y"]["axis"]["values"] == [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    assert layers[1]["mark"]["color"] == page.COLORS["generating_rule"] and layers[1]["encoding"]["y2"]["field"] == "rule"
    assert "Mean predicted" in markdown and "Observed" in markdown


def test_value_labels_follow_theme_and_model_hues_are_distinct(monkeypatch):
    fake = MagicMock()
    fake.context.theme.type = "dark"
    monkeypatch.setattr(page, "st", fake)
    assert page.label_color() == page.LABEL_LIGHT
    fake.context.theme.type = "light"
    assert page.label_color() == page.LABEL_DARK
    model_colours = [page.COLORS[m] for m in page.MODELS]
    assert len(set(model_colours)) == 3 and page.TRAINING_COLOR not in model_colours
    assert page.TRAINING_COLOR.lower() not in ("#3a3a3a", "#000000")  # bright, not dark grey
