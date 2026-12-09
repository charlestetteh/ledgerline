"""Paid preparer block, Form 8879 and Form 8867 bookkeeping. All data here is invented."""
import datetime
from decimal import Decimal as D

from test_education import student
from test_ty2026 import load

PART_ONE = ["1", "2", "3", "4a", "5", "6", "7a", "8"]


def answer(g, lines, value="yes"):
    for n in lines:
        g.set(f"/form8867Line{n}", value)


def test_form_8867_not_required_without_the_credits():
    g = load("single-50k-no-credits")
    assert g.get("/form8867Required") is False
    assert g.get("/form8867Ready") is True


def test_form_8867_required_for_the_american_opportunity_credit():
    g = student(load("single-50k-no-credits"))
    assert g.get("/form8867ClaimsAotc") is True
    assert g.get("/form8867Required") is True
    assert g.get("/form8867Ready") is False
    answer(g, PART_ONE)
    g.set("/form8867Line4a", "no")          # nothing looked wrong, so 4b and 4c are not asked
    g.set("/form8867Line7a", "no")
    assert g.get("/form8867Complete") is False   # Part IV and the certification are still open
    answer(g, ["13a", "13b"])
    assert g.get("/form8867Complete") is False
    g.set("/form8867Line15", "no")
    assert g.get("/form8867Complete") is False   # line 15 must be yes
    g.set("/form8867Line15", "yes")
    assert g.get("/form8867Complete") is True
    assert g.get("/form8867Ready") is True


def test_form_8867_follow_up_questions_are_needed_after_a_yes():
    g = student(load("single-50k-no-credits"))
    answer(g, PART_ONE + ["13a", "13b", "15"])
    assert g.get("/form8867Complete") is False   # 4a and 7a are yes, so 4b, 4c and 7b are owed
    answer(g, ["4b", "4c", "7b"])
    assert g.get("/form8867Complete") is True


def test_form_8867_head_of_household_and_child_credits():
    import pathlib
    names = [p.stem for p in (pathlib.Path(__file__).parent.parent / "vendor/direct-file-ty2024/scenarios").glob("*.json")]
    found = None
    for n in sorted(names):
        h = load(n)
        if h.is_complete("/totalTax") and h.get("/isFilingStatusHOH") and h.get("/earnedIncomeCredit") > 0 \
                and h.get("/totalCtcAndOdc") + h.get("/additionalCtc") > 0:
            found = h
            break
    assert found is not None
    g = found
    assert g.get("/form8867Required") is True
    answer(g, PART_ONE + ["4b", "4c", "7b", "15"])
    assert g.get("/form8867Complete") is False
    answer(g, ["9a", "9b", "9c"])
    assert g.get("/form8867Complete") is False
    answer(g, ["10a", "10b", "11", "12"])
    assert g.get("/form8867Complete") is False
    answer(g, ["14"])
    assert g.get("/form8867Complete") is True


def test_form_8879_amounts_and_completeness():
    g = load("single-50k-no-credits")
    assert g.get("/form8879Line1") == D(49667)
    assert g.get("/form8879Line2") == D(3781)
    assert g.get("/form8879Line3") == D(15000)
    assert g.get("/form8879Line4") == D(11219)
    assert g.get("/form8879Line5") == 0
    assert g.get("/form8879Complete") is False
    g.set("/eroEfin", "123456")
    g.set("/eroPin", "24680")
    g.set("/paidPreparerFirmName", "Example Tax Service")
    g.set("/primaryFilerPinEntry", "eroEnters")
    g.set("/primaryFilerSignaturePin", "13579")
    assert g.get("/form8879Complete") is False
    g.set("/primaryFilerSigned8879On", datetime.date(2027, 2, 1))
    assert g.get("/form8879Complete") is True


def test_form_8879_joint_return_needs_both_signatures():
    g = load("hsa-mfj-one-8889-v2")
    g.set("/eroEfin", "123456")
    g.set("/eroPin", "24680")
    g.set("/paidPreparerFirmName", "Example Tax Service")
    for who in ("primaryFiler",):
        g.set(f"/{who}PinEntry", "eroEnters")
        g.set(f"/{who}SignaturePin", "13579")
        g.set(f"/{who}Signed8879On", datetime.date(2027, 2, 1))
    assert g.get("/form8879Complete") is False
    g.set("/secondaryFilerPinEntry", "taxpayerEnters")
    g.set("/secondaryFilerSignaturePin", "97531")
    g.set("/secondaryFilerSigned8879On", datetime.date(2027, 2, 1))
    assert g.get("/form8879Complete") is True


def test_paid_preparer_block():
    g = load("single-50k-no-credits")
    assert g.get("/paidPreparerBlockComplete") is False
    g.set("/paidPreparerName", "Pat Preparer")
    g.set("/paidPreparerPtin", "P01234567")
    g.set("/paidPreparerFirmName", "Example Tax Service")
    g.set("/paidPreparerFirmAddress", {"streetAddress": "1 Main St", "city": "Anytown", "stateOrProvence": "OH",
                                        "postalCode": "43000"})
    g.set("/paidPreparerPhone", "+16145550100")
    assert g.get("/paidPreparerBlockComplete") is True
