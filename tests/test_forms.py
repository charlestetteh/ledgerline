"""The line-by-line form view. All data here is invented."""
from decimal import Decimal as D

from ledgerline import entry, forms
from test_mef import simple  # noqa: F401  (the worked single-filer return)
from test_ty2026 import DICTIONARY


def lines(view, key):
    return {(l["line"], l["label"]): l["value"] for f in view if f["key"] == key for l in f["lines"]}


def by_number(view, key):
    return {l["line"]: l["value"] for f in view if f["key"] == key for l in f["lines"] if l["line"]}


def test_every_fact_named_exists():
    assert forms.check_facts(DICTIONARY) == []


def test_worked_return():
    g = simple(DICTIONARY)
    view = forms.render(g)
    assert [f["key"] for f in view] == ["1040", "w2", "8879", "it1040"]
    f1040 = by_number(view, "1040")
    assert f1040["1a"] == "52,000" and f1040["11"] == "52,000" and f1040["12"] == "16,100"
    assert f1040["15"] == "35,900" and f1040["24"] == "4,063" and f1040["34"] == "1,137"
    assert "37" not in f1040 and "2b" not in f1040           # zero lines are left out
    assert "26" not in f1040                                 # so are optional entries nobody made
    assert lines(view, "1040")[("", "Filing status")] == "single"
    assert by_number(view, "w2")["1"] == "52,000"
    assert [f["title"] for f in view if f["key"] == "w2"] == ["Form W-2: Acme Test Co"]
    assert by_number(view, "8879") == {"1": "52,000", "2": "4,063", "3": "5,200", "4": "1,137"}
    assert by_number(view, "it1040")["13"] == "987"


def test_zero_lines_can_be_shown():
    view = forms.render(simple(DICTIONARY), skip_blank=False)
    assert by_number(view, "1040")["37"] == "0"


def test_unanswered_figures_show_as_needing_answers():
    from ledgerline.newreturn import blank_return
    view = forms.render(blank_return(DICTIONARY))
    f = next(f for f in view if f["key"] == "1040")
    agi = next(l for l in f["lines"] if l["line"] == "11")
    assert agi["value"] == "needs answers" and agi["known"] is False


def test_business_brings_schedule_c_se_1_and_2():
    g = simple(DICTIONARY)
    g.set("/businesses", ["b1"])
    for key, value in [("filer", "primary"), ("name", "Test Lawn Care"), ("materiallyParticipated", True),
                       ("otherReceipts", "20000"), ("supplies", "2000")]:
        entry.enter(g, f"/businesses/#b1/{key}", value)
    view = forms.render(g)
    keys = [f["key"] for f in view]
    for k in ("schedule1", "schedule2", "schedulec", "schedulese-primary"):
        assert k in keys
    assert "schedulese-secondary" not in keys
    c = by_number(view, "schedulec")
    assert c["1"] == "20,000" and c["22"] == "2,000" and c["31"] == "18,000" and c["G"] == "Yes"
    se = by_number(view, "schedulese-primary")
    assert se["2"] == "18,000"
    assert D(se["12"].replace(",", "")) == D(by_number(view, "schedule2")["4"].replace(",", ""))
    assert by_number(view, "schedule1")["3"] == "18,000"
