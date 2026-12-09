"""Working with the IRS schema package.

The IRS sends the schemas and business rules to approved software developers through the
e-Services secure mailbox; they are not downloadable publicly and are not kept in this
repository. Unzip the package somewhere and point LEDGERLINE_MEF_SCHEMAS at it, or put it in
`schemas/` at the top of the repository (git ignores that folder).
"""
import os
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

from .mapping import Document, ReturnMap

XS = "{http://www.w3.org/2001/XMLSchema}"
DEFAULT = Path(__file__).resolve().parent.parent.parent / "schemas"


class SchemasMissing(FileNotFoundError):
    pass


def schema_root(root: str | Path | None = None) -> Path:
    path = Path(root or os.environ.get("LEDGERLINE_MEF_SCHEMAS") or DEFAULT).expanduser()
    if not path.is_dir() or not any(path.rglob("*.xsd")):
        raise SchemasMissing(
            f"No IRS schema package at {path}. It arrives in the e-Services secure mailbox once the "
            "e-file application is approved with the Software Developer role. Unzip it there, or set "
            "LEDGERLINE_MEF_SCHEMAS to where it is.")
    return path


def find(root: Path, file_name: str) -> Path:
    """A schema file by name, wherever the package keeps it (names compared without case)."""
    hits = sorted(p for p in root.rglob("*.xsd") if p.name.lower() == file_name.lower())
    if not hits:
        raise SchemasMissing(f"{file_name} is not in the schema package at {root}.")
    return hits[0]


@dataclass(frozen=True)
class SchemaError:
    line: int
    message: str

    def __str__(self) -> str:
        return f"line {self.line}: {self.message}"


def validate(xml: bytes, xsd: Path) -> list[SchemaError]:
    """Schema errors in `xml`, empty when it is valid. Paths in the xsd's includes resolve
    relative to the file, as the IRS package expects."""
    schema = etree.XMLSchema(etree.parse(str(xsd)))
    doc = etree.fromstring(xml)
    if schema.validate(doc):
        return []
    return [SchemaError(e.line, e.message) for e in schema.error_log]


def validate_return(rmap: ReturnMap, xml: bytes, root: str | Path | None = None) -> list[SchemaError]:
    return validate(xml, find(schema_root(root), rmap.schema_files["return"]))


def validate_manifest(rmap: ReturnMap, xml: bytes, root: str | Path | None = None) -> list[SchemaError]:
    return validate(xml, find(schema_root(root), rmap.schema_files["manifest"]))


# ---------------------------------------------------------------- comparing the mapping with the schemas

def _element_tree(xsd: Path, name: str) -> dict | None:
    """{child name: {"required": bool, "children": {...}}} for the element `name` declared in `xsd`,
    following types declared in the same file. None when the file does not declare it."""
    tree = etree.parse(str(xsd)).getroot()
    types = {t.get("name"): t for t in tree.iter(XS + "complexType") if t.get("name")}
    top = next((e for e in tree.findall(XS + "element") if e.get("name") == name), None)
    if top is None:
        return None

    def children(el, seen: tuple) -> dict:
        ctype = el.find(XS + "complexType")
        if ctype is None:
            ref = (el.get("type") or "").split(":")[-1]
            if ref in seen or ref not in types:
                return {}
            ctype, seen = types[ref], seen + (ref,)
        out: dict = {}

        def scan(node, optional: bool) -> None:
            for child in node:
                if child.tag == XS + "element" and child.get("name"):
                    out[child.get("name")] = {
                        "required": not optional and child.get("minOccurs", "1") != "0",
                        "children": children(child, seen)}
                elif child.tag in (XS + "sequence", XS + "all", XS + "complexContent", XS + "extension"):
                    scan(child, optional or child.get("minOccurs") == "0")
                elif child.tag == XS + "choice":
                    scan(child, True)
        scan(ctype, False)
        return out

    return children(top, ())


@dataclass(frozen=True)
class Finding:
    document: str
    kind: str        # "no schema file" | "unknown element" | "required element not mapped" | "out of order"
    element: str

    def __str__(self) -> str:
        return f"{self.document}: {self.kind}: {self.element}"


def crosscheck(rmap: ReturnMap, root: str | Path | None = None) -> list[Finding]:
    """Compares each mapped document with `<DocumentName>.xsd` in the package: element names the
    schema does not have, required elements the mapping never writes, and elements written in a
    different order from the schema's. Validation of a built return is the final word; this
    finds most naming mistakes without needing a test return for every case."""
    base = schema_root(root)
    findings: list[Finding] = []

    def compare(doc: str, items, spec: dict, path: str) -> None:
        names = list(spec)
        last = -1
        mapped = set()
        for node in items:
            here = f"{path}{node.xml}"
            if node.xml not in spec:
                findings.append(Finding(doc, "unknown element", here))
                continue
            mapped.add(node.xml)
            position = names.index(node.xml)
            if position < last:
                findings.append(Finding(doc, "out of order", here))
            last = max(last, position)
            if node.items:
                compare(doc, node.items, spec[node.xml]["children"], here + "/")
        for name, info in spec.items():
            if info["required"] and name not in mapped:
                findings.append(Finding(doc, "required element not mapped", f"{path}{name}"))

    for document in rmap.documents:
        try:
            spec = _element_tree(find(base, f"{document.name}.xsd"), document.name)
        except SchemasMissing:
            spec = None
        if spec is None:
            findings.append(Finding(document.name, "no schema file", f"{document.name}.xsd"))
            continue
        compare(document.name, document.items, spec, "")
    return findings
