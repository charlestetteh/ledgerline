# Ledgerline (working name)

A private, preparer-side tool for preparing and e-filing Form 1040 and Ohio IT 1040 returns.
Status: the calculation engine runs the IRS Direct File TY2024 rules and agrees with Direct File's
original engine on every fact of 161 saved test returns (two known exceptions, see docs).
Nothing here can file a return yet, and the rules are still tax year 2024.

- `ledgerline/factgraph.py`: fact-graph engine that reads the IRS Direct File fact dictionary format.
- `vendor/direct-file-ty2024/`: the Direct File TY2024 fact dictionary (public domain / CC0), unmodified.
- `ledgerline/scenario.py`: loads a saved Direct File return into the engine.
- `tools/replay.py`: runs every saved return and prints the headline figures.
- `tools/compare_reference.py`, `tools/reference/DumpFacts.scala`: produce and compare reference
  results from Direct File's original Scala engine.
- `tools/inventory.py`: reports what the dictionary holds and how much of it the engine can evaluate.
- `docs/direct-file-inventory.md`: what carries over from Direct File and what is built new.

Run the tests: `python3 -m pytest -q`

Rule: this repository holds code and invented test data only. No client data, ever.
