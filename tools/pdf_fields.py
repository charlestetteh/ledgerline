"""List the fillable fields of a PDF, for writing rules/authforms/*.toml.
Usage: python tools/pdf_fields.py forms/irs/f2848.pdf"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ledgerline.authforms import fields_of  # noqa: E402

for f in fields_of(Path(sys.argv[1])):
    print(f"p{f['page']}  {f['kind']:5} {f['name']}  | {f['tooltip']}  {' '.join(f['states'])}")
