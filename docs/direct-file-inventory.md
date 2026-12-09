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

## How much our engine runs today

```
facts: 3030  writable: 615  derived: 2415  tagged for MeF export: 611
derived facts our engine can already evaluate: 1174 of 2415 (48%)

per module (facts / derived / runnable):
  cdcc                          199  166  115
  constants                      48   48   34
  copy                            2    2    2
  ctcOdc                         78   74   69
  dependentsBenefitSplit         39   26    0
  dependentsRelationship         21   16    0
  educatorAdjustment             13   10    8
  eitc                           99   89   81
  elderlyAndDisabled             97   87   63
  estimatedPayments              13    7    6
  familyAndHousehold            263  220   15
  filers                        242  181  124
  filingStatus                   46   44   37
  flow                           36   26   25
  form1099Misc                   25   17    6
  form1099Rs                    177  131    4
  formW2s                       374  268   31
  hsa                           222  188   46
  imported                       68   12    5
  income                         87   78   77
  interest                       83   58    9
  mefTypes                        6    6    6
  paymentMethod                  16   12   12
  ptc                           392  324  147
  refundPrefs                    24   15    8
  saversCredits                  86   83   78
  schedule2                       2    2    2
  schedule3                      14   14   14
  signing                        46   30   26
  socialSecurity                 43   35   16
  spouseSection                  34   29   25
  standardDeduction              15   15   15
  studentLoanAdjustment          23   20   20
  taxCalculations                46   46   43
  unemployment                   50   35    5
  validations                     1    1    0

operators still to implement (derived facts using each):
  Filter                 112
  CollectionSum          101
  CollectionSize         90
  EnumOptions            62
  Value                  22
  Allow                  19
  Input                  19
  StripChars             19
  EnumOptionsContains    15
  Options                15
  Trim                   12
  Multiplicand           11
  StepwiseMultiply       11
  Rate                   11
  Collection             11
  Index                  10
  IndexOf                10
  Length                 9
  Paste                  8
  AsString               7
  EnumOption             7
  Condition              7
  Find                   4
  ToUpper                4
  RoundToInt             4
  LastName               2
  MiddleInitial          2
  FirstName              2
  TruncateNameForMeF     2
  Suffix                 2
  EnumOptionsSize        2
  TruncateCents          2
  EIN                    1
  FirstNCollectionItems  1
  Days                   1
  Minimum                1
  AsDecimalString        1
  Today                  1
```

Next engine work, in order of payoff: collections (Filter, CollectionSum, CollectionSize, Find, "*" and
"../" paths), enum option sets, StepwiseMultiply (the tax brackets), string helpers. Then replay the
163 scenarios and compare every computed fact.
