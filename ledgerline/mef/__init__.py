"""E-file (IRS Modernized e-File) output.

The pieces:
  mapping   which fact goes into which XML element, read from rules/mef/<year>/*.toml
  build     turns a return (fact graph) into the Return XML described by the mapping
  schema    validates that XML against the IRS schema package, once Charles has it, and
            checks the mapping's element names against the schemas
  package   submission id, manifest and the zip archive MeF expects
  checks    everything that must be true before a return may be packaged for filing

Nothing here sends anything. See docs/mef.md for what is provisional.
"""
