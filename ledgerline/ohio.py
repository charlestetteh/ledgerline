"""Ohio helpers that sit outside the fact dictionary: the school district table."""
import csv
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "rules" / "ohio"


@dataclass(frozen=True)
class SchoolDistrict:
    number: str
    name: str
    rate_percent: Decimal
    earned_income_base: bool


@lru_cache
def school_districts(year: int = 2026) -> dict[str, SchoolDistrict]:
    with open(DATA / f"school_districts_{year}.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))
    out = {r["number"]: SchoolDistrict(r["number"], r["name"], Decimal(r["rate_percent"]), r["base"] == "E")
           for r in rows}
    if len(out) != len(rows):
        raise ValueError("duplicate school district number")
    return out


def apply_school_district(graph, number: str, year: int = 2026) -> SchoolDistrict | None:
    """Enter a district on a return. A number not in the table means no school district tax."""
    if not (len(number) == 4 and number.isdigit()):
        raise ValueError("a school district number has four digits")
    d = school_districts(year).get(number)
    graph.set("/ohioSchoolDistrictNumber", number)
    graph.set("/ohioSchoolDistrictHasIncomeTax", d is not None)
    if d is not None:
        graph.set("/ohioSchoolDistrictRatePercent", d.rate_percent)
        graph.set("/ohioSchoolDistrictUsesEarnedIncomeBase", d.earned_income_base)
    return d
