"""A married couple with one child, built from a blank return by answering only what the
interview-style question list asks for. Figures are worked by hand in the comments."""
from decimal import Decimal
from pathlib import Path

import pytest

from ledgerline import entry
from ledgerline.factgraph import FactDictionary
from ledgerline.mef import checks
from ledgerline.needs import missing
from ledgerline.newreturn import blank_return

HERE = Path(__file__).parent
YES = {"livedTogetherAllYearWithSpouse", "tpClaims", "isUsCitizenFullYear"}
PICK = {"filingStatus": "marriedFilingJointly", "filingStatusChoice": "wantsMarriedFilingJointly",
        "relationshipCategory": "childOrDescendants", "childRelationship": "biologicalChild",
        "residencyDuration": "allYear", "monthsLivedWithTPInUS": "twelve", "ssnEmploymentValidity": "neither",
        "tinType": "ssn", "wasK12Educators": "neither"}


@pytest.fixture(scope="module")
def dictionary():
    return FactDictionary.load(HERE.parent / "rules" / "ty2026")


def start(dictionary):
    g = blank_return(dictionary)
    entry.enter(g, "/maritalStatus", "married")
    entry.enter(g, "/address", {"streetAddress": "100 Test St", "city": "Pickerington", "stateOrProvence": "OH",
                                "postalCode": "43147"})
    for filer, first, tin, born in (("primary", "Testa", "400-01-1234", "1985-05-05"),
                                    ("spouse", "Sam", "400-01-2345", "1986-06-06")):
        for key, value in (("firstName", first), ("lastName", "Sample"), ("tin", tin), ("dateOfBirth", born),
                           ("isUsCitizenFullYear", True), ("canBeClaimed", False), ("isBlind", False),
                           ("isDisabled", False), ("isStudent", False)):
            entry.enter(g, f"/filers/#{filer}/{key}", value)
    g.set("/formW2s", ["w1"])
    for key, value in (("filer", "primary"), ("employerName", "Acme Test Co"), ("ein", "31-1234567"),
                       ("writableWages", "64000"), ("writableFederalWithholding", "4200"),
                       ("writableOasdiWages", "64000"), ("writableOasdiWithholding", "3968"),
                       ("writableMedicareWages", "64000"), ("writableMedicareWithholding", "928")):
        entry.enter(g, f"/formW2s/#w1/{key}", value)
    g.set("/familyAndHousehold", ["c1"])
    for key, value in (("firstName", "Kid"), ("lastName", "Sample"), ("tin", "400-01-3456"),
                       ("dateOfBirth", "2018-03-03")):
        entry.enter(g, f"/familyAndHousehold/#c1/{key}", value)
    return g


def interview(g, dictionary, first_only):
    asked = []
    for _ in range(60):
        todo = sorted({p for t in checks.MUST_COMPUTE for p in missing(g, t, first_only=first_only)})
        if not todo:
            return asked
        for p in todo:
            key = p.rsplit("/", 1)[-1]
            asked.append(p)
            if entry.definition(dictionary, p).writable_type == "Boolean":
                entry.enter(g, p, key in YES)
            else:
                entry.enter(g, p, PICK[key] if key in PICK else (entry.enum_options(g, p)
                                                                 or entry.declared_options(dictionary, p))[-1])
    raise AssertionError(f"the question list never emptied: {todo}")


def test_family_return_completes_with_hand_worked_figures(dictionary):
    g = start(dictionary)
    interview(g, dictionary, first_only=True)
    assert g.get("/filingStatus") == "marriedFilingJointly"
    assert g.get("/agi") == Decimal("64000")
    assert g.get("/standardDeduction") == Decimal("32200")
    assert g.get("/taxableIncome") == Decimal("31800")
    # Tax table row 31,800-31,850, midpoint 31,825: 10% of 24,800 = 2,480; 12% of 7,025 = 843; tax 3,323.
    # One child under 17 with an SSN: child tax credit 2,200. 3,323 - 2,200 = 1,123.
    assert g.get("/totalCtc") == Decimal("2200")
    assert g.get("/totalTax") == Decimal("1123")
    assert g.get("/overpayment") == Decimal("3077")  # 4,200 withheld - 1,123
    assert g.get("/balanceDue") == Decimal("0")


def test_interview_order_asks_far_fewer_questions_and_agrees(dictionary):
    a, b = start(dictionary), start(dictionary)
    short = interview(a, dictionary, first_only=True)
    full = interview(b, dictionary, first_only=False)
    assert len(short) < len(full) / 2
    assert set(short) <= set(full)
    for path in checks.MUST_COMPUTE:
        assert a.get(path) == b.get(path)
