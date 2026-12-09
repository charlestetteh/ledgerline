# Ledgerline (working name)

A private, preparer-side tool for preparing and e-filing Form 1040 and Ohio IT 1040 returns.
Status: foundations. Nothing here can file a return yet.

- `ledgerline/factgraph.py`: fact-graph engine that reads the IRS Direct File fact dictionary format.
- `vendor/direct-file-ty2024/`: the Direct File TY2024 fact dictionary (public domain / CC0), unmodified.
- `tools/inventory.py`: reports what the dictionary holds and how much of it the engine can evaluate.
- `docs/direct-file-inventory.md`: what carries over from Direct File and what is built new.

Run the tests: `python3 -m pytest -q`

Rule: this repository holds code and invented test data only. No client data, ever.
