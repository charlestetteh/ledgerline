# E-file output

What exists, what is provisional, and what to do when the IRS schema package arrives.

## State of things (2026-12-09)

The framework is built and tested. **No return can be filed with it yet**, by design:

- The IRS distributes the 2026 schemas and business rules only to approved software developers,
  through the e-Services secure mailbox. The e-file application is pending, so we do not have them.
  (The IRS release memo of 2026-11-05 names Form 1040 tax year 2026 version 5.0.)
- The mapping in `rules/mef/ty2026/` was written from memory of earlier years' schemas. Every part
  is marked `verified = false`. Names, order, code values and the header are all likely to need
  correction, and line 13b (Schedule 1-A) is an outright guess because no earlier schema had it.
- `checks.prepare_submission` refuses to package a return while any part it uses is unverified,
  while the schema package is absent, or while the XML fails schema validation.

Nothing in this code sends anything anywhere. Transmission is not written.

## The pieces

| File | What it does |
|---|---|
| `rules/mef/ty2026/return.toml` | Namespace, version, attribute names, return header, manifest, and the list of forms a return may call for |
| `rules/mef/ty2026/irs1040.toml`, `irsw2.toml` | Which fact goes in which element, in schema order |
| `ledgerline/mef/mapping.py` | Reads and checks those files |
| `ledgerline/mef/build.py` | Return (fact graph) to XML; formats amounts, SSNs, dates, checkboxes, name controls |
| `ledgerline/mef/schema.py` | Validates XML against the IRS package; compares the mapping with the schemas |
| `ledgerline/mef/package.py` | Submission id and the zip archive |
| `ledgerline/mef/checks.py` | Every reason a return may not be filed; `prepare_submission`; `draft` |
| `tools/check_mef_mapping.py` | The comparison, as a command |

The mapping is data, not code, so correcting it against the schemas means editing TOML files.
The format is described at the top of `ledgerline/mef/mapping.py`.

## What stops a return from being packaged

`checks.blockers` lists all of these at once:

- unanswered questions behind AGI, taxable income, tax, payments, refund or amount owed
- self-employment or education-credit facts outside what the software supports
- a Form 1095-A (premium tax credit rules are not updated to 2026)
- Form 8879 not complete; Form 8867 required and not complete
- a form the return needs that has no mapping yet (today that is everything except the main form
  and W-2: Schedules 1, 1-A, 2, 3, C, SE, 8812, EIC, Forms 8863, 8867, 8995, 2441, 1099-R, 8889, 8962)
- any unverified part of the mapping
- required elements with no value, or values that cannot be written in the element's format
- the schema package missing, or the return or manifest failing schema validation

## When the schema package arrives

1. Unzip it into `schemas/` at the top of the repository (git ignores it; do not commit it) or set
   `LEDGERLINE_MEF_SCHEMAS`.
2. Confirm `return_version`, the attribute names and `schema_files` in `return.toml` against it.
3. Run `python3 tools/check_mef_mapping.py`. Fix every unknown element, ordering problem and
   unmapped required element, document by document.
4. Build drafts of test returns and run `schema.validate_return` until they pass.
5. Add the missing forms' mapping files, one at a time, listing each in `documents`.
6. Read the business rules (the package's PDF or workbook) and add checks for the ones that apply.
7. Only then set `verified = true`, per file, and say in the commit what was compared.
8. Run the IRS Assurance Testing System scenarios. Passing ATS is what the IRS accepts, not our tests.

## Known gaps in the provisional mapping

- Dependent relationship codes are passed through untranslated.
- Employer name control uses the personal-name rule; business name controls differ.
- Digital assets question is written as "false" with no entry behind it.
- Third-party designee, identity protection PINs, prior-year AGI, direct debit, state W-2 locality
  lines, W-2 box 12 and box 14 are not mapped.
- The manifest's element names are from memory.
- Ohio: nothing yet. Ohio accepts returns through the same federal/state MeF channel with its own
  schemas, which come from the Ohio Department of Taxation after developer registration.

## Sources

- IRS, MeF Submission Composition Guide (submission id layout, zip layout, documentId rules).
- IRS release memo, tax year 2026 MeF schema and business rules for individual returns, version 5.0.

## Tests

`tests/test_mef.py`. The end-to-end tests use a **stand-in** schema and mapping in
`tests/fixtures/` whose element names are invented; they prove the machinery, not the IRS mapping.
