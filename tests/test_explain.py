"""Where a figure comes from. All data is invented."""
import pytest

from ledgerline import entry
from ledgerline.explain import explain
from test_mef import simple
from test_ty2026 import DICTIONARY


def names(e):
    return {i.path: i for i in e.inputs}


def test_a_sum_lists_its_parts_with_their_values():
    g = simple(DICTIONARY)
    e = explain(g, "/totalDeductions")
    assert e.value == "16,100" and e.known and not e.entered
    parts = names(e)
    assert parts["/standardOrItemizedDeductions"].value == "16,100"
    assert parts["/charitableDeductionForNonItemizers"].value == "0"
    assert set(parts) == {"/standardOrItemizedDeductions", "/qualifiedBusinessIncomeDeduction",
                          "/schedule1ATotalDeductions", "/charitableDeductionForNonItemizers"}


def test_a_collection_figure_reaches_each_item_and_then_the_entry():
    g = simple(DICTIONARY)
    assert list(names(explain(g, "/wages"))) == ["/formW2s/#w1/wages"]
    below = explain(g, "/formW2s/#w1/wages")
    entered = names(below)["/formW2s/#w1/writableWages"]
    assert entered.entered and entered.value == "52,000"
    leaf = explain(g, "/formW2s/#w1/writableWages")
    assert leaf.entered and leaf.inputs == ()


def test_only_the_branch_taken_is_listed():
    g = simple(DICTIONARY)
    single = names(explain(g, "/filingStatusStandardDeduction"))
    assert "/singleOrMFSStandardDeduction" in single
    assert "/MFJStandardDeduction" not in single and "/HoHStandardDeduction" not in single


def test_unentered_optional_entries_say_so():
    g = simple(DICTIONARY)
    parts = names(explain(g, "/ohioTotalTax"))
    assert parts["/ohioUseTax"].value == "not entered" and parts["/ohioUseTax"].entered
    entry.enter(g, "/ohioUseTax", "12")
    assert names(explain(g, "/ohioTotalTax"))["/ohioUseTax"].value == "12"


def test_unknown_facts_are_refused():
    g = simple(DICTIONARY)
    with pytest.raises(KeyError):
        explain(g, "/noSuchFact")
