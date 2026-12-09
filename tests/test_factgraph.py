from decimal import Decimal
from pathlib import Path

import pytest

from ledgerline.factgraph import FactDictionary, Graph, Incomplete, UnsupportedOperator

MINI = """
<FactDictionaryModule><Facts>
  <Fact path="/wages"><Writable><Dollar/></Writable></Fact>
  <Fact path="/interest"><Writable><Dollar/></Writable></Fact>
  <Fact path="/isBlind"><Writable><Boolean/></Writable></Fact>
  <Fact path="/status"><Writable><Enum optionsPath="/statusOptions"/></Writable></Fact>
  <Fact path="/totalIncome"><Derived><Add>
    <Dependency path="/wages"/><Dependency path="/interest"/></Add></Derived></Fact>
  <Fact path="/deduction"><Derived><Switch>
    <Case><When><Equal><Left><Dependency path="/status"/></Left>
      <Right><Enum optionsPath="/statusOptions">single</Enum></Right></Equal></When>
      <Then><Dollar>100</Dollar></Then></Case>
    <Case><When><True/></When><Then><Dollar>200</Dollar></Then></Case>
  </Switch></Derived></Fact>
  <Fact path="/taxable"><Derived><GreaterOf><Dollar>0</Dollar><Subtract>
    <Minuend><Dependency path="/totalIncome"/></Minuend>
    <Subtrahends><Dependency path="/deduction"/></Subtrahends></Subtract></GreaterOf></Derived></Fact>
  <Fact path="/tax"><Derived><Round><Multiply>
    <Dependency path="/taxable"/><Rational>1/10</Rational></Multiply></Round></Derived></Fact>
  <Fact path="/blindOrRich"><Derived><Any><Dependency path="/isBlind"/>
    <GreaterThan><Left><Dependency path="/wages"/></Left><Right><Dollar>1000</Dollar></Right></GreaterThan>
  </Any></Derived></Fact>
  <Fact path="/odd"><Derived><Frobnicate><String>x</String></Frobnicate></Derived></Fact>
</Facts></FactDictionaryModule>
"""


@pytest.fixture
def d():
    return FactDictionary.from_string(MINI)


def test_chain_of_derived_facts(d):
    g = Graph(d, {"/wages": "1234.56", "/interest": 10, "/status": "single"})
    assert g.get("/totalIncome") == Decimal("1244.56")
    assert g.get("/taxable") == Decimal("1144.56")
    assert g.get("/tax") == Decimal("114")


def test_switch_falls_to_default_and_floor_at_zero(d):
    g = Graph(d, {"/wages": 50, "/interest": 0, "/status": "joint"})
    assert g.get("/deduction") == Decimal("200")
    assert g.get("/taxable") == Decimal("0")


def test_rounds_half_up(d):
    g = Graph(d, {"/wages": 205, "/interest": 0, "/status": "single"})
    assert g.get("/tax") == Decimal("11")  # 10.5 rounds up


def test_missing_input_is_incomplete_not_zero(d):
    g = Graph(d, {"/wages": 500, "/status": "single"})
    with pytest.raises(Incomplete):
        g.get("/tax")
    assert not g.is_complete("/tax")
    assert not g.result("/tax").has_value


def test_any_short_circuits_past_missing_input(d):
    assert Graph(d, {"/wages": 5000}).get("/blindOrRich") is True
    with pytest.raises(Incomplete):
        Graph(d, {"/wages": 5}).get("/blindOrRich")


def test_changing_an_input_recomputes(d):
    g = Graph(d, {"/wages": 1000, "/interest": 0, "/status": "single"})
    assert g.get("/tax") == Decimal("90")
    g.set("/wages", 2000)
    assert g.get("/tax") == Decimal("190")


def test_cannot_enter_a_derived_fact(d):
    with pytest.raises(ValueError):
        Graph(d).set("/tax", 5)


def test_unimplemented_operator_is_named_not_guessed(d):
    with pytest.raises(UnsupportedOperator) as e:
        Graph(d).get("/odd")
    assert e.value.op == "Frobnicate"


COLL = """
<FactDictionaryModule><Facts>
  <Fact path="/w2s"><Writable><Collection/></Writable></Fact>
  <Fact path="/w2s/*/wages"><Writable><Dollar/></Writable></Fact>
  <Fact path="/w2s/*/isBig"><Derived><GreaterThan><Left><Dependency path="../wages"/></Left>
    <Right><Dollar>100</Dollar></Right></GreaterThan></Derived></Fact>
  <Fact path="/totalWages"><Derived><CollectionSum><Dependency path="/w2s/*/wages"/></CollectionSum></Derived></Fact>
  <Fact path="/bigCount"><Derived><Count><Dependency path="/w2s/*/isBig"/></Count></Derived></Fact>
  <Fact path="/bigW2s"><Derived><Filter path="/w2s"><Dependency path="isBig"/></Filter></Derived></Fact>
  <Fact path="/bigWages"><Derived><CollectionSum><Dependency path="/bigW2s/*/wages"/></CollectionSum></Derived></Fact>
  <Fact path="/firstBig"><Derived><Find path="/w2s"><Dependency path="isBig"/></Find></Derived></Fact>
  <Fact path="/firstBigWages"><Derived><Dependency path="/firstBig/wages"/></Derived></Fact>
  <Fact path="/optIn"><Writable><Boolean/></Writable><Placeholder><False/></Placeholder></Fact>
  <Fact path="/bracket"><Derived><StepwiseMultiply><Multiplicand><Dependency path="/totalWages"/></Multiplicand>
    <Rate><Rational>50/50</Rational></Rate></StepwiseMultiply></Derived></Fact>
</Facts></FactDictionaryModule>
"""


@pytest.fixture
def c():
    g = Graph(FactDictionary.from_string(COLL))
    g.set("/w2s", ["a", "b", "c"])
    g.set("/w2s/#a/wages", "50.25")
    g.set("/w2s/#b/wages", 300)
    g.set("/w2s/#c/wages", 1000)
    return g


def test_collection_facts_evaluate_per_item(c):
    assert c.get("/w2s/*/isBig") == [False, True, True]
    assert c.get("/w2s/#b/isBig") is True


def test_sum_and_count_over_a_collection(c):
    assert c.get("/totalWages") == Decimal("1350.25")
    assert c.get("/bigCount") == 2


def test_filter_makes_a_sub_collection(c):
    assert c.get("/bigWages") == Decimal("1300.00")


def test_find_makes_an_alias_to_one_item(c):
    assert c.get("/firstBigWages") == Decimal("300.00")


def test_sum_is_incomplete_when_an_item_is_missing(c):
    c.set("/w2s", ["a", "b", "c", "d"])
    assert not c.result("/totalWages").has_value


def test_empty_collection_sums_to_zero():
    g = Graph(FactDictionary.from_string(COLL))
    g.set("/w2s", [])
    assert g.get("/totalWages") == Decimal("0.00")


def test_placeholder_gives_a_value_that_is_not_complete(c):
    r = c.result("/optIn")
    assert r.value is False and not r.complete
    c.set("/optIn", True)
    assert c.result("/optIn") == c.result("/optIn").__class__(True)


def test_stepwise_multiply_keeps_unsimplified_rate(c):
    assert c.get("/bracket") == Decimal("1350.00")  # 1350.25 -> whole $50 steps


VENDOR = Path(__file__).resolve().parent.parent / "vendor" / "direct-file-ty2024" / "tax"


def test_loads_the_whole_direct_file_dictionary():
    real = FactDictionary.load(VENDOR)
    assert len(real.facts) == 3030
    assert Graph(real).get("/taxYear") == 2024
