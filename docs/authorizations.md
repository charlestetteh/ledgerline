# Forms 2848 and 8821

The app fills the IRS's own fillable PDF with a client's name, address and SSN and the preparer's
details, for the client to sign. In a return, open "Forms 2848 and 8821" in the side menu.

- **Your details** (name, address, CAF number, PTIN, phone, and for Form 2848 the Part II
  designation) are entered once under Settings and kept in the encrypted client file. They are
  never written to the repository.
- **Tax matters**: up to three rows of type of tax, form number, and years. The IRS rejects
  "all years"; list each year or a range.
- A joint return needs one form per spouse.
- Nothing is transmitted. The signed form is uploaded by the preparer at IRS.gov ("Submit Forms
  2848 and 8821 online"), or mailed or faxed to the CAF unit. Requests made inside Tax Pro
  Account are a separate IRS process and cannot be driven from here.

## What must be in place

1. The blank forms, unchanged from the IRS, at `forms/irs/f2848.pdf` and `forms/irs/f8821.pdf`.
2. A field mapping for each, `rules/authforms/f2848.toml` and `f8821.toml`, written against that
   revision and marked `verified = true` only after a filled test form has been read line by line.
   `python tools/pdf_fields.py forms/irs/f2848.pdf` lists the field names.
3. `pypdf` installed (`run.command` installs it).

Until then the app lists what is missing instead of producing a form. Signature lines, dates,
checkboxes for specific acts, and Form 2848 Part II's signature are left for pen and ink.

## Which form

Form 8821 lets the preparer receive and inspect the client's tax information. Form 2848 lets a
representative act for the client before the IRS; who may sign Part II, and how far an unenrolled
return preparer's authority goes, is set out in the Form 2848 instructions and Circular 230.
