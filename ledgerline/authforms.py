"""Form 2848 (power of attorney) and Form 8821 (tax information authorization), filled from a
client's return and the preparer's own details, as a PDF for the client to sign.

The software fills the IRS's own fillable PDF; it never draws a look-alike form. Three things
are needed and each is checked before anything is produced:
  - the blank form, at forms/irs/f2848.pdf or forms/irs/f8821.pdf
  - a mapping from the values below to that PDF's field names, rules/authforms/<form>.toml,
    written against a named revision of the form and marked verified
  - the representative's details, kept in the encrypted client file (never in the repository)

Nothing here sends anything. The signed form is uploaded by the preparer at IRS.gov
("Submit Forms 2848 and 8821 online"), or mailed or faxed to the CAF unit.
"""
from __future__ import annotations

import io
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from .factgraph import Graph, _as_string

ROOT = Path(__file__).resolve().parent.parent
BLANKS = ROOT / "forms" / "irs"
MAPPINGS = ROOT / "rules" / "authforms"
FORMS = {"2848": "Form 2848, Power of Attorney and Declaration of Representative",
         "8821": "Form 8821, Tax Information Authorization"}

# What the preparer enters once. (key, label, required)
REPRESENTATIVE_FIELDS = (
    ("name", "Name", True), ("street", "Street address", True), ("city", "City", True),
    ("state", "State", True), ("zip", "ZIP code", True), ("caf", "CAF number", True),
    ("ptin", "PTIN", True), ("phone", "Telephone", True), ("fax", "Fax", False),
    ("designation", "Form 2848 Part II designation letter (a to r)", False),
    ("jurisdiction", "Form 2848 Part II licensing jurisdiction or authority", False),
    ("licence", "Form 2848 Part II bar, licence, certification or enrollment number", False),
)
MATTER_ROWS = 3  # both forms give three rows for tax matters


class NotReady(Exception):
    """The form cannot be produced yet. `problems` says what is missing, in plain words."""
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Matter:
    description: str = "Income"   # type of tax
    form: str = "1040"            # tax form number
    periods: str = ""             # years or periods, e.g. "2023 through 2026"

    @property
    def blank(self) -> bool:
        return not (self.description or self.form or self.periods)


@dataclass(frozen=True)
class FormMap:
    form: str
    revision: str                 # the revision of the IRS form the field names were read from
    verified: bool
    fields: dict[str, list[str]]  # value key -> PDF field names
    checked: dict[str, str] = field(default_factory=dict)  # value key -> the "on" state of a checkbox


def load_map(form: str, directory: Path | None = None) -> FormMap | None:
    path = (directory or MAPPINGS) / f"f{form}.toml"
    if not path.exists():
        return None
    data = tomllib.loads(path.read_text())
    fields = {k: ([v] if isinstance(v, str) else list(v)) for k, v in data.get("fields", {}).items()}
    return FormMap(form, str(data.get("revision", "")), bool(data.get("verified", False)), fields,
                   dict(data.get("checkboxes", {})))


# ---------------------------------------------------------------- values

def _entered(graph: Graph, path: str) -> Any:
    return graph._values.get(path)


def taxpayer(graph: Graph, who: str) -> dict[str, str]:
    """Name, address, TIN and phone of one filer ("primary" or "spouse"), from what was entered."""
    base = f"/filers/#{who}/"
    name = " ".join(str(x).strip() for x in (_entered(graph, base + "firstName"),
                                             _entered(graph, base + "writableMiddleInitial"),
                                             _entered(graph, base + "lastName")) if x)
    address = _entered(graph, "/address") or {}
    tin, phone = _entered(graph, base + "tin"), _entered(graph, "/phone")
    return {"name": name, "street": str(address.get("streetAddress", "")),
            "city": str(address.get("city", "")), "state": str(address.get("stateOrProvence", "")),
            "zip": str(address.get("postalCode", "")),
            "tin": _as_string(tin) if tin else "", "phone": _phone(phone)}


def _phone(value: Any) -> str:
    if not value:
        return ""
    digits = "".join(c for c in str(value if not isinstance(value, dict) else "".join(map(str, value.values())))
                     if c.isdigit())[-10:]
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}" if len(digits) == 10 else str(value)


def values(form: str, client: Mapping[str, str], representative: Mapping[str, str],
           matters: list[Matter]) -> dict[str, str]:
    """Every value the form can carry, under stable keys the mapping files refer to."""
    rep = {k: str(representative.get(k, "") or "").strip() for k, _, _ in REPRESENTATIVE_FIELDS}
    out = {
        "taxpayer.name": client["name"], "taxpayer.street": client["street"],
        "taxpayer.cityStateZip": _city_line(client),
        "taxpayer.nameAndAddress": "\n".join(x for x in (client["name"], client["street"], _city_line(client)) if x),
        "taxpayer.tin": client["tin"], "taxpayer.phone": client["phone"],
        "representative.name": rep["name"], "representative.street": rep["street"],
        "representative.cityStateZip": _city_line(rep),
        "representative.nameAndAddress": "\n".join(x for x in (rep["name"], rep["street"], _city_line(rep)) if x),
        "representative.caf": rep["caf"], "representative.ptin": rep["ptin"],
        "representative.phone": rep["phone"], "representative.fax": rep["fax"],
    }
    if form == "2848":
        out.update({"representative.designation": rep["designation"],
                    "representative.jurisdiction": rep["jurisdiction"],
                    "representative.licence": rep["licence"]})
    for n, m in enumerate([m for m in matters if not m.blank][:MATTER_ROWS], start=1):
        out.update({f"matter{n}.description": m.description, f"matter{n}.form": m.form,
                    f"matter{n}.periods": m.periods})
    return out


def _city_line(p: Mapping[str, str]) -> str:
    city, rest = p.get("city", ""), " ".join(x for x in (p.get("state", ""), p.get("zip", "")) if x)
    return ", ".join(x for x in (city, rest) if x)


def problems(form: str, client: Mapping[str, str], representative: Mapping[str, str] | None,
             matters: list[Matter], *, blanks: Path | None = None, mappings: Path | None = None) -> list[str]:
    out = []
    if form not in FORMS:
        return [f"Form {form} is not one this software fills."]
    if not ((blanks or BLANKS) / f"f{form}.pdf").exists():
        out.append(f"The blank Form {form} is missing. Save the IRS PDF as forms/irs/f{form}.pdf.")
    fmap = load_map(form, mappings)
    if fmap is None:
        out.append(f"Form {form} has no field mapping yet (rules/authforms/f{form}.toml).")
    elif not fmap.verified:
        out.append(f"The field mapping for Form {form} has not been checked against the form.")
    for key, label in (("name", "name"), ("street", "street address"), ("city", "city"), ("state", "state"),
                       ("zip", "ZIP code"), ("tin", "SSN or ITIN")):
        if not client.get(key):
            out.append(f"The taxpayer's {label} is not entered.")
    if not representative:
        out.append("Your representative details are not entered yet (Settings).")
    else:
        for key, label, required in REPRESENTATIVE_FIELDS:
            if required and not str(representative.get(key, "") or "").strip():
                out.append(f"Your {label} is not entered (Settings).")
        if form == "2848" and not str(representative.get("designation", "") or "").strip():
            out.append("Form 2848 needs your Part II designation letter (Settings).")
    rows = [m for m in matters if not m.blank]
    if not rows:
        out.append("No tax matter is entered (type of tax, form number, years).")
    for m in rows:
        if not (m.description and m.form and m.periods):
            out.append("Each tax matter needs a type of tax, a form number and the years or periods.")
            break
    return out


# ---------------------------------------------------------------- the PDF

def fields_of(pdf: bytes | Path) -> list[dict[str, Any]]:
    """The fillable fields of a PDF: name, kind, tooltip, page. For writing and checking a mapping."""
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf) if isinstance(pdf, bytes) else str(pdf))
    out = []
    for number, page in enumerate(reader.pages, start=1):
        for annot in page.get("/Annots") or []:
            a = annot.get_object()
            if a.get("/Subtype") != "/Widget":
                continue
            name, node, tip, kind = [], a, None, None
            while node is not None:
                if "/T" in node:
                    name.append(str(node["/T"]))
                tip = tip or node.get("/TU")
                kind = kind or node.get("/FT")
                node = node["/Parent"].get_object() if "/Parent" in node else None
            states = [str(s) for s in (a.get("/AP", {}).get("/N", {}) or {}).keys()] if kind == "/Btn" else []
            out.append({"name": ".".join(reversed(name)), "kind": str(kind or ""), "tooltip": str(tip or ""),
                        "page": number, "states": states})
    return out


def fill(blank: bytes | Path, field_values: Mapping[str, str]) -> bytes:
    """The blank PDF with the named fields filled. Unknown field names are an error, not ignored."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject
    reader = PdfReader(io.BytesIO(blank) if isinstance(blank, bytes) else str(blank))
    known = {f["name"] for f in fields_of(blank)}
    unknown = sorted(set(field_values) - known)
    if unknown:
        raise NotReady([f"The form has no field named {n}." for n in unknown[:5]])
    writer = PdfWriter()
    writer.append(reader)
    by_short = {}
    for full, value in field_values.items():
        by_short[full] = value
        by_short[full.rsplit(".", 1)[-1]] = value  # pypdf matches on the partial name
    for page in writer.pages:
        if page.get("/Annots"):
            writer.update_page_form_field_values(page, by_short, auto_regenerate=False)
    writer.set_need_appearances_writer(True)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def produce(form: str, graph: Graph, who: str, representative: Mapping[str, str] | None,
            matters: list[Matter], *, blanks: Path | None = None, mappings: Path | None = None) -> bytes:
    """The filled form as PDF bytes, or NotReady naming everything that stands in the way."""
    client = taxpayer(graph, who)
    found = problems(form, client, representative, matters, blanks=blanks, mappings=mappings)
    if found:
        raise NotReady(found)
    fmap = load_map(form, mappings)
    data = values(form, client, representative or {}, matters)
    field_values = {}
    for key, names in fmap.fields.items():
        if key not in data:
            raise NotReady([f"The mapping for Form {form} names a value this software does not have: {key}."])
        for name in names:
            field_values[name] = data[key]
    return fill((blanks or BLANKS) / f"f{form}.pdf", field_values)
