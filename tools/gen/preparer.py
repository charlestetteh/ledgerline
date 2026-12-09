"""Writes rules/additions-ty2026/preparer.xml. Usage: python tools/gen/preparer.py"""
from pathlib import Path

from xmlkit import cmp, dep, derived, dollar, module, op, switch, writable

OUT = Path(__file__).resolve().parents[2] / "rules" / "additions-ty2026" / "preparer.xml"

HEADER = """ Paid preparer data: the preparer block of Form 1040, Form 8879 (e-file signature
     authorization, Rev. 12-2026) and Form 8867 (due diligence checklist, Rev. 11-2026).
     Not part of Direct File; written for Ledgerline.
     These rules hold the answers and say whether each form is required and filled in. They do
     not judge the answers: Form 8867 is the preparer's own certification under IRC 6695(g),
     and a "no" is recorded, never corrected.
     Form 8867 question numbers follow the November 2026 revision. """

PIN = '<Limit type="Match">\n  <String>(?!00000)[0-9]{5}</String>\n</Limit>'
YES = '<Enum optionsPath="/dueDiligenceAnswerOptions">yes</Enum>'

# number, question (short), part: "all" | "eic" | "ctc" | "aotc" | "hoh" | "cert"
QUESTIONS = [
    ("1", "Return prepared from information the taxpayer gave or that was reasonably obtained", "all"),
    ("2", "Required worksheets completed for each credit claimed", "all"),
    ("3", "Knowledge requirement met: taxpayer interviewed, information reviewed", "all"),
    ("4a", "Did any information seem incorrect, incomplete or inconsistent", "all"),
    ("4b", "If so, reasonable inquiries were made", "all"),
    ("4c", "If so, the inquiries were documented", "all"),
    ("5", "Record retention requirement met", "all"),
    ("6", "Taxpayer asked whether documents could be provided if audited", "all"),
    ("7a", "Taxpayer asked whether a credit was disallowed or reduced in an earlier year", "all"),
    ("7b", "If so, Form 8862 completed", "all"),
    ("8", "If self-employed, questions asked to complete Schedule C correctly", "all"),
    ("9a", "Eligible for the earned income credit with the children claimed, or without one", "eic"),
    ("9b", "Asked whether each child lived with the taxpayer over half the year", "eic"),
    ("9c", "Tiebreaker rules explained", "eic"),
    ("10a", "Taxpayer's SSN is eligible for the child tax credit", "ctc"),
    ("10b", "Each qualifying person is a citizen, national or resident and the taxpayer's dependent", "ctc"),
    ("11", "Residency rule for the child tax credit explained", "ctc"),
    ("12", "Rules for children of divorced or separated parents explained, including Form 8332", "ctc"),
    ("13a", "Taxpayer's SSN is eligible for the American opportunity credit", "aotc"),
    ("13b", "Substantiation provided, such as Form 1098-T or receipts", "aotc"),
    ("14", "Unmarried or considered unmarried, and paid over half the cost of the home for a qualifying person", "hoh"),
    ("15", "Preparer certifies all answers are true, correct and complete", "cert"),
]
# Answered only when the question before them was answered yes.
FOLLOW_UPS = {"4b": "4a", "4c": "4a", "7b": "7a"}


def q(n: str) -> str:
    return f"/form8867Line{n}"


def answered(n: str) -> str:
    if n in FOLLOW_UPS:
        asked = FOLLOW_UPS[n]
        return op("Any", op("IsComplete", dep(q(n))),
                  op("All", op("IsComplete", dep(q(asked))), op("Not", cmp("Equal", dep(q(asked)), YES))))
    return op("IsComplete", dep(q(n)))


def part_done(part: str) -> str:
    return op("All", *[answered(n) for n, _, p in QUESTIONS if p == part])


f = [
    writable("/paidPreparerName", "Preparer's name", "<String />"),
    writable("/paidPreparerPtin", "Preparer tax identification number", "<String />",
             '<Limit type="Match">\n  <String>P[0-9]{8}</String>\n</Limit>'),
    writable("/paidPreparerIsSelfEmployed", "Preparer is self-employed", "<Boolean />"),
    writable("/paidPreparerFirmName", "Firm's name", "<String />"),
    writable("/paidPreparerFirmEin", "Firm's EIN (blank for a sole proprietor without one)", "<EIN />"),
    writable("/paidPreparerFirmAddress", "Firm's address", "<Address />"),
    writable("/paidPreparerPhone", "Firm's phone number", "<PhoneNumber />"),
    writable("/eroEfin", "Electronic filing identification number", "<String />",
             '<Limit type="Match">\n  <String>[0-9]{6}</String>\n</Limit>'),
    writable("/eroPin", "ERO's five-digit self-selected PIN", "<String />", PIN),
    derived("/paidPreparerBlockComplete", "The paid preparer block can be printed",
            op("All", op("IsComplete", dep("/paidPreparerName")), op("IsComplete", dep("/paidPreparerPtin")),
               op("IsComplete", dep("/paidPreparerFirmName")), op("IsComplete", dep("/paidPreparerFirmAddress")),
               op("IsComplete", dep("/paidPreparerPhone")))),

    # Form 8879
    derived("/pinEntryOptions", "Who enters the taxpayer's PIN",
            op("EnumOptions", "<String>eroEnters</String>", "<String>taxpayerEnters</String>")),
    writable("/primaryFilerPinEntry", "Taxpayer PIN: entered by the ERO or by the taxpayer",
             '<Enum optionsPath="/pinEntryOptions" />'),
    writable("/primaryFilerSignaturePin", "Taxpayer's five-digit PIN", "<String />", PIN),
    writable("/primaryFilerSigned8879On", "Date the taxpayer signed Form 8879", "<Day />"),
    writable("/secondaryFilerPinEntry", "Spouse PIN: entered by the ERO or by the spouse",
             '<Enum optionsPath="/pinEntryOptions" />'),
    writable("/secondaryFilerSignaturePin", "Spouse's five-digit PIN", "<String />", PIN),
    writable("/secondaryFilerSigned8879On", "Date the spouse signed Form 8879", "<Day />"),
    derived("/form8879Line1", "Adjusted gross income", dep("/agi")),
    derived("/form8879Line2", "Total tax", dep("/totalTax")),
    derived("/form8879Line3", "Federal income tax withheld", dep("/totalWithholding")),
    derived("/form8879Line4", "Amount to be refunded", dep("/overpayment")),
    derived("/form8879Line5", "Amount owed", dep("/balanceDue")),
    derived("/form8879Complete", "Form 8879 is signed and ready to keep on file",
            op("All", op("IsComplete", dep("/eroEfin")), op("IsComplete", dep("/eroPin")),
               op("IsComplete", dep("/paidPreparerFirmName")),
               op("IsComplete", dep("/primaryFilerPinEntry")), op("IsComplete", dep("/primaryFilerSignaturePin")),
               op("IsComplete", dep("/primaryFilerSigned8879On")),
               op("Any", op("Not", dep("/isFilingStatusMFJ")),
                  op("All", op("IsComplete", dep("/secondaryFilerPinEntry")),
                     op("IsComplete", dep("/secondaryFilerSignaturePin")),
                     op("IsComplete", dep("/secondaryFilerSigned8879On"))))),
            "The ERO keeps the signed form for three years; it is not sent to the IRS."),

    # Form 8867
    derived("/dueDiligenceAnswerOptions", "Answers on Form 8867",
            op("EnumOptions", "<String>yes</String>", "<String>no</String>", "<String>notApplicable</String>")),
    derived("/form8867ClaimsEic", "The return claims the earned income credit",
            cmp("GreaterThan", dep("/earnedIncomeCredit"), dollar(0))),
    derived("/form8867ClaimsCtc", "The return claims the child tax credit, additional child tax credit or credit for other dependents",
            op("Any", cmp("GreaterThan", dep("/totalCtcAndOdc"), dollar(0)),
               cmp("GreaterThan", dep("/additionalCtc"), dollar(0)))),
    derived("/form8867ClaimsAotc", "The return claims the American opportunity credit",
            cmp("GreaterThan", dep("/americanOpportunityCreditAfterPhaseout"), dollar(0))),
    derived("/form8867ClaimsHoh", "The return uses head of household status", dep("/isFilingStatusHOH")),
    derived("/form8867Required", "Form 8867 must go with the return",
            op("Any", dep("/form8867ClaimsEic"), dep("/form8867ClaimsCtc"), dep("/form8867ClaimsAotc"),
               dep("/form8867ClaimsHoh"))),
    writable("/form8867DocumentsReliedOn", "Line 5: documents the taxpayer provided that were relied on", "<String />"),
]
for n, text, _part in QUESTIONS:
    f.append(writable(q(n), f"Form 8867 line {n}: {text}", '<Enum optionsPath="/dueDiligenceAnswerOptions" />'))

PARTS = [("eic", "/form8867ClaimsEic"), ("ctc", "/form8867ClaimsCtc"), ("aotc", "/form8867ClaimsAotc"),
         ("hoh", "/form8867ClaimsHoh")]
f += [
    derived("/form8867Complete", "Every question that applies has an answer and line 15 is yes",
            op("All", part_done("all"),
               *[op("Any", op("Not", dep(flag)), part_done(part)) for part, flag in PARTS],
               op("IsComplete", dep(q("15"))), cmp("Equal", dep(q("15")), YES))),
    derived("/form8867Ready", "Form 8867 is either not needed or complete",
            op("Any", op("Not", dep("/form8867Required")), dep("/form8867Complete"))),
]

OUT.write_text(module(HEADER, f))
print("wrote", OUT)
