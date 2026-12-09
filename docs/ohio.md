# Ohio IT 1040 and SD 100, tax year 2026

Rules: `rules/additions-ty2026/ohio.xml` (written by `tools/gen/ohio.py`). District table:
`rules/ohio/school_districts_2026.csv`. Tests: `tests/test_ohio.py`.

## Sources, and how firm they are

- Ohio Department of Taxation, DRAFT 2026 IT 1040 / SD 100 instruction booklet, marked "subject to
  change until January 2027": the 2026 rate (nothing on the first $26,050 of taxable nonbusiness
  income, then $332 plus 2.75% of the excess), exemption amounts ($2,400 / $2,150 / $1,900, and
  nothing at $500,000 of modified AGI), credit rules, and the new $500,000 limit on the joint
  filing credit. The draft's cover letter says $26,650 where its table says $26,050; the table and
  its worked example ($68,050 gives $1,487) agree with each other, so the rules use $26,050.
- Ohio Revised Code 5747.054 (child care credit), 5747.055 (retirement and senior credits),
  5748.01 (school district tax bases).
- 2025 forms for the line structure. Line numbers are expected to shift on the 2026 forms (the
  draft already cites different Schedule of Adjustments line numbers), so facts are named for what
  they are, not by line number.
- "School Districts 2026" list for district numbers, rates and tax base type.

Everything here must be rechecked against the final 2026 booklet and forms, expected January 2027.

## Scope

In: full-year Ohio residents in one school district all year; Social Security and business income
deductions (automatic); common adjustments by entry; retirement income, senior citizen, child
care, exemption, joint filing and earned income credits; SD 100 on either tax base.

Out: part-year residents and nonresidents; moves between districts; lump sum credits; business
and certificate credits; the resident credit worksheet (a computed figure can be entered);
amended returns; the IT/SD 2210 penalty computation (a figure can be entered).

## Still to do before Ohio filing

- Ohio's software developer approval and e-file testing are separate from the IRS's. The 2026
  dates and test package have not been obtained yet.
- Check the district table against the Department's list line by line.
- Ohio withholding is entered as one figure; a Schedule of Ohio Withholding built from the W-2s
  is not done.
