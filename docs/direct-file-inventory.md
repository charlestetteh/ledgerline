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

## How well our engine matches the original (2026-12-09)

Every operator the TY2024 dictionary uses is implemented.

The original Scala Fact Graph was built from source and run on all 161 saved returns with
tools/reference/DumpFacts.scala, writing the result of every one of the 3,030 facts for each
return. Our engine is compared with that on three points per fact: does it have a value, is it
complete, and what is the value. Result: 487,828 of 487,830 fact results agree. tests/test_reference.py
repeats this comparison on every test run.

The two that differ are in one scenario (edc-failing-validation-dev): the original engine refuses an
imported address with country "USA" as invalid when loading the return. We do not validate entered
values yet.

Separately, tests/test_scenarios.py checks the tax on taxable income (all 161) and the standard
deduction (152) against a calculation written independently from the TY2024 law, and one return by hand.

## What this does and does not establish

It establishes that our engine computes what Direct File's engine computed for these 161 returns,
including every credit. It does not establish more than that:

- Agreement is with Direct File, not with the law directly. Direct File was in production for TY2024,
  which is strong evidence, but a mistake in its rules would be reproduced here.
- 161 returns do not reach every branch of 3,030 rules. Rules no scenario exercises are untested.
- Addresses, TINs, EINs and bank accounts are compared on has-value and completeness, not content.
- Six facts depend on today's date. The reference was produced on 2026-12-09 and the tests pin that moment.
- Everything is tax year 2024.

Known gaps in the port: entered values are not validated (`<Limit>` rules, address/TIN formats, the
TIN "all zeros allowed" flag); `explain` (how a number was reached) was dropped in the rewrite and
needs to come back; nested collections are not supported (the TY2024 dictionary has none).
