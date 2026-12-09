"""Writes rules/additions-ty2026/law2026.xml. Usage: python tools/gen/law2026.py"""
from pathlib import Path

from xmlkit import dep, derived, dollar, if_joint, module, op, or_zero, writable

OUT = Path(__file__).resolve().parents[2] / "rules" / "additions-ty2026" / "law2026.xml"

HEADER = """ Smaller 2026 law changes that Direct File's 2024 rules did not have. Written for Ledgerline.

     1. Charitable deduction for people who do not itemize. IRC 170(p) as amended by Public Law
        119-21 section 70424, for years beginning after 2025: up to $1,000 ($2,000 on a joint
        return) of cash gifts to public charities. IRC 63(b)(4) subtracts it in arriving at
        taxable income, so it does not change adjusted gross income. Gifts to donor-advised funds
        and supporting organizations do not count, and there is no carryover; the entry must
        already leave those out. Every return this software prepares takes the standard
        deduction, so the deduction is always available.

     2. Child tax credit identification. IRC 24(h)(7) as amended by Public Law 119-21 section
        70104, for years beginning after 2024: no child tax credit for any child unless the
        taxpayer (either spouse on a joint return) has a Social Security number issued to a
        citizen or valid for employment. Under 24(h)(4)(C) a child who loses the credit this way
        still counts for the $500 credit for other dependents.
        Assumption shared with Schedule 1-A: a filer's Social Security number counts unless the
        return marks it not valid for employment. The screens must always ask. """

NOT_INVALID = lambda who: op("Not", op("All", op("IsComplete", dep(f"/{who}/ssnNotValidForEmployment")),
                                        dep(f"/{who}/ssnNotValidForEmployment")))
FILER_SSN = lambda who: op("All", dep(f"/{who}/tin/isSSN"), NOT_INVALID(who))

f = [
    writable("/charitableCashContributions", "Cash gifts to qualifying public charities during the year",
             description="Leave out gifts to donor-advised funds and supporting organizations, and anything "
                         "that is not cash, check or card."),
    derived("/charitableDeductionLimit", "Most a non-itemizer can deduct for cash gifts",
            if_joint(dollar(2000), dollar(1000))),
    derived("/charitableDeductionForNonItemizers", "Charitable deduction for non-itemizers",
            op("LesserOf", or_zero("/charitableCashContributions"), dep("/charitableDeductionLimit")),
            "IRC 170(p). Reduces taxable income, not adjusted gross income."),
    derived("/ctcTaxpayerHasSsn", "A filer has a Social Security number that meets the child tax credit test",
            op("Any", FILER_SSN("primaryFiler"), op("All", dep("/isFilingStatusMFJ"), FILER_SSN("secondaryFiler"))),
            "IRC 24(h)(7)(A)(i)."),
]

OUT.write_text(module(HEADER, f))
print("wrote", OUT)
