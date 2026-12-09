# Test fixtures

`mef/` and `mef_schema/` are a **stand-in** e-file mapping and schema written for the tests. They
are shaped like the IRS package (same namespace, a Return with a header and documents, a
manifest) so the builder, validator, cross-checker and packager can be exercised end to end, but
the element names and rules are invented. They are not the IRS schemas and say nothing about
whether the real mapping in `rules/mef/` is right.
