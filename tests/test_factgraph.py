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
  <Fact path="/odd"><Derived><Paste><String>x</String></Paste></Derived></Fact>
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
    with pytest.raises(Incomplete) as e:
        g.get("/tax")
    assert e.value.path == "/interest"
    assert not g.is_complete("/tax")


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
    assert e.value.op == "Paste"


def test_explain_traces_inputs(d):
    g = Graph(d, {"/wages": 1000, "/interest": 0, "/status": "single"})
    out = g.explain("/tax")
    assert "/tax = Decimal('90')" in out and "  /taxable" in out and "/wages" in out


VENDOR = Path(__file__).resolve().parent.parent / "vendor" / "direct-file-ty2024" / "tax"


def test_loads_the_whole_direct_file_dictionary():
    real = FactDictionary.load(VENDOR)
    assert len(real.facts) == 3030
    assert Graph(real).get("/taxYear") == 2024
