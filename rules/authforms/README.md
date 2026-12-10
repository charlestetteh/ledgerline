# Field mappings for Forms 2848 and 8821

One file per form, `f2848.toml` and `f8821.toml`, written against the blank PDF in `forms/irs/`:

```toml
revision = "Rev. January 2021"   # printed at the top left of the form
verified = true                   # set only after a filled test form has been read line by line

[fields]                          # value key = PDF field name, or a list of names
"taxpayer.name" = "topmostSubform[0].Page1[0].f1_1[0]"
```

List a form's field names with `python tools/pdf_fields.py forms/irs/f2848.pdf`.
Value keys are produced by `ledgerline.authforms.values`: `taxpayer.name`, `.street`,
`.cityStateZip`, `.nameAndAddress`, `.tin`, `.phone`; `representative.name`, `.street`,
`.cityStateZip`, `.nameAndAddress`, `.caf`, `.ptin`, `.phone`, `.fax`, and for Form 2848
`.designation`, `.jurisdiction`, `.licence`; `matter1.description`, `matter1.form`,
`matter1.periods`, and the same for `matter2` and `matter3`.

Until a form has its blank PDF and a verified mapping, the app says so instead of producing it.
