# Direct File inventory (2026-12-09)

Source: github.com/IRS-Public/direct-file at commit e365f9f43446, archived, tax year 2024.
License: US public domain, CC0 1.0 worldwide (LICENSE copied to vendor/direct-file-ty2024/).

## What is in the repository

| Piece | Where | Carries over? |
| --- | --- | --- |
| Fact dictionary: 3,030 facts in 36 XML modules (615 entered, 2,415 computed) | backend/src/main/resources/tax | Yes. Copied to vendor/direct-file-ty2024/tax. Our engine reads this format directly. |
| Fact Graph engine (270 Scala files) | fact-graph-scala | As the reference for operator behaviour; we re-implement in Python. |
| Scenario tests: 163 full-return JSON scenarios plus about 25 topic test files | df-client/df-client-app/src/test/factDictionaryTests | Yes, as answer keys once collections work in our engine. |
| PDF templates for 2024 forms | backend/src/main/resources/pdf/2024 | Layout reference only; 2026 forms differ. |
| submit / status services (A2A send, acknowledgment polling) | submit, status | Year two. |
| Fact-to-MeF-XML generation | Not present. The backend has a stub (`String xml = "<xml>"`) where it was. | No. Built new from the TY2026 schemas. 611 facts are tagged `mef="true"`, which tells us which facts feed the XML. |
| MeF SDK, real software ID / EFIN, auth | Removed or placeholders | No. |

## Tax coverage of the dictionary

Covered: Form 1040 core, filing status, dependents, standard deduction, W-2, interest (Schedule B),
1099-R, 1099-MISC (limited), Social Security, unemployment, EITC, child tax credit / ODC (8812),
child and dependent care credit (2441), premium tax credit (8962), HSA (8889), saver's credit (8880),
credit for elderly or disabled (Schedule R), student loan interest, educator expenses, estimated payments,
Schedules 1, 2, 3 (the lines those items use).

Not covered (build new): Schedule C, Schedule SE, 1099-NEC business income, education credits (8863),
dividends, itemized deductions, capital gains, all TY2025/TY2026 law changes (Schedule 1-A),
paid-preparer data (8879, 8867, preparer block), every Ohio form.

## How much our engine runs (updated 2026-12-09, second pass)

- Operators implemented cover 97% of the computed facts. Still missing: name and string formatting
  helpers used for the e-file output (Paste, AsString, IndexOf, TruncateNameForMeF, ...) and Today.
- All 161 saved Direct File returns load and compute AGI, taxable income, total tax, payments,
  refund and balance due, each marked complete.

## What has actually been verified, and what has not

The saved returns contain inputs only. Direct File published expected values for just one of them
(three figures for ats-1). So "it computes" is not yet "it is right" for most facts.

Verified:
- Tax on taxable income for all 161 returns, against an independent re-computation of the TY2024
  Tax Table and brackets in tests/test_scenarios.py. All 161 match.
- Standard deduction for the 152 returns where the filer is not a dependent. All match.
- single-50k-no-credits end to end, by hand. ats-1 against Direct File's three golden values.

Not yet verified: every credit (EITC, child tax credit, child care, premium tax credit, saver's,
elderly), HSA, Social Security taxability, 1099-R handling. The plan for these is to run the
original Scala engine on the same 161 returns and compare every fact, plus hand-checked cases.

Known gaps in the port: `explain` (trace of how a number was reached) was dropped in the rewrite and
needs to come back; TIN "all zeros allowed" flag; nested collections; writable-value limits
(`<Limit>`) are not enforced.
