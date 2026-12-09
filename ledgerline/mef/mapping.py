"""The fact-to-XML mapping. It lives in data files so it can be corrected against the IRS
schemas without touching code.

A mapping file describes one XML document (a form). Its `[[item]]` entries are written in the
order the schema wants the elements. An item is either a leaf, which takes its text from

    fact  = "/agi"            a fact (inside an `each`, a name relative to the item)
    param = "softwareId"      a value handed to the builder (ids, timestamps)
    value = "IRS"             fixed text

or a container, which has its own `[[item.item]]` entries and may repeat:

    each = "/familyAndHousehold"   one element per item of the collection
    when = "isClaimedDependent"    ...only where this fact is true

Leaf options: type (see build.FORMATS), part (one field of an address, bank account, ...),
codes (a table from the fact's value to the schema's code), omit ("zero", "false" or "empty"),
required (a missing value is reported instead of skipped), max (longest text allowed).
"""
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from ..factgraph import FactDictionary

ROOT = Path(__file__).resolve().parent.parent.parent / "rules" / "mef"
LEAF_KEYS = {"xml", "fact", "param", "value", "type", "part", "codes", "omit", "required", "max", "when", "note"}
NODE_KEYS = {"xml", "each", "when", "item", "attrs", "note"}
TYPES = {"text", "amount", "int", "ssn", "ein", "date", "checkbox", "boolean", "code", "phone", "zip",
         "name_control", "timestamp", "decimal"}


class MappingError(ValueError):
    pass


@dataclass(frozen=True)
class Node:
    xml: str
    fact: str = ""
    param: str = ""
    value: str = ""
    type: str = "text"
    part: str = ""
    codes: Mapping[str, str] = field(default_factory=dict)
    omit: str = ""
    required: bool = False
    max: int = 0
    when: str = ""
    each: str = ""
    items: tuple["Node", ...] = ()
    attrs: Mapping[str, str] = field(default_factory=dict)

    @property
    def leaf(self) -> bool:
        return not self.items

    def walk(self):
        yield self
        for child in self.items:
            yield from child.walk()


@dataclass(frozen=True)
class Document:
    key: str                 # file name without .toml
    name: str                # the XML element, e.g. IRS1040
    verified: bool           # a person has checked every element against the IRS schema
    when: str = ""           # include the document only when this fact is true
    each: str = ""           # one document per item of this collection
    items: tuple[Node, ...] = ()
    attrs: Mapping[str, str] = field(default_factory=dict)

    def walk(self):
        for item in self.items:
            yield from item.walk()


@dataclass(frozen=True)
class ReturnMap:
    year: int
    namespace: str
    root: str
    return_version: str
    verified: bool
    attributes: Mapping[str, str]       # our name for an attribute -> the schema's name
    header: Document
    documents: tuple[Document, ...]
    manifest: Document
    schema_files: Mapping[str, str]     # "return" / "manifest" -> file name inside the IRS package
    requires: tuple[Mapping[str, str], ...] = ()   # forms a return may call for; see return.toml


def _node(raw: dict, where: str) -> Node:
    if "xml" not in raw:
        raise MappingError(f"{where}: an item has no xml name")
    where = f"{where}/{raw['xml']}"
    children = raw.get("item")
    if children is not None:
        extra = set(raw) - NODE_KEYS
        if extra:
            raise MappingError(f"{where}: a container cannot have {sorted(extra)}")
        return Node(xml=raw["xml"], each=raw.get("each", ""), when=raw.get("when", ""),
                    attrs=dict(raw.get("attrs", {})), items=tuple(_node(c, where) for c in children))
    extra = set(raw) - LEAF_KEYS
    if extra:
        raise MappingError(f"{where}: unknown keys {sorted(extra)}")
    sources = [k for k in ("fact", "param", "value") if raw.get(k)]
    if len(sources) != 1:
        raise MappingError(f"{where}: needs exactly one of fact, param or value")
    kind = raw.get("type", "text")
    if kind not in TYPES:
        raise MappingError(f"{where}: unknown type {kind!r}")
    if kind == "code" and not raw.get("codes"):
        raise MappingError(f"{where}: a code needs a codes table")
    if raw.get("omit", "") not in ("", "zero", "false", "empty"):
        raise MappingError(f"{where}: omit must be zero, false or empty")
    return Node(xml=raw["xml"], fact=raw.get("fact", ""), param=raw.get("param", ""), value=raw.get("value", ""),
                type=kind, part=raw.get("part", ""), codes=dict(raw.get("codes", {})), omit=raw.get("omit", ""),
                required=bool(raw.get("required", False)), max=int(raw.get("max", 0)), when=raw.get("when", ""))


def _document(key: str, raw: dict, default_verified: bool = False) -> Document:
    if "name" not in raw:
        raise MappingError(f"{key}: no document name")
    return Document(key=key, name=raw["name"], verified=bool(raw.get("verified", default_verified)),
                    when=raw.get("when", ""), each=raw.get("each", ""), attrs=dict(raw.get("attrs", {})),
                    items=tuple(_node(i, raw["name"]) for i in raw.get("item", [])))


def load(year: int = 2026, root: Path | None = None) -> ReturnMap:
    folder = (root or ROOT) / f"ty{year}"
    with open(folder / "return.toml", "rb") as f:
        top = tomllib.load(f)
    docs = []
    for key in top["documents"]:
        with open(folder / f"{key}.toml", "rb") as f:
            docs.append(_document(key, tomllib.load(f)))
    return ReturnMap(year=year, namespace=top["namespace"], root=top.get("root", "Return"),
                     return_version=top["return_version"], verified=bool(top.get("verified", False)),
                     attributes=dict(top["attributes"]), header=_document("header", top["header"]),
                     documents=tuple(docs), manifest=_document("manifest", top["manifest"]),
                     schema_files=dict(top.get("schema_files", {})),
                     requires=tuple(dict(r) for r in top.get("requires", [])))


def check_facts(rmap: ReturnMap, dictionary: FactDictionary) -> list[str]:
    """Every fact the mapping names must exist in the rule dictionary. Returns what does not."""
    bad: list[str] = []

    def resolve(path: str, base: str) -> str:
        return path if path.startswith("/") else f"{base}/*/{path}"

    def visit(node: Node, base: str, where: str) -> None:
        where = f"{where}/{node.xml}"
        if node.each:
            base = resolve(node.each, base) if not node.each.startswith("/") else node.each
            if base not in dictionary.facts:
                bad.append(f"{where}: collection {base}")
        for name in (node.fact, node.when):
            if name:
                abstract = _abstract(resolve(name, base))
                if abstract not in dictionary.facts:
                    bad.append(f"{where}: {abstract}")
        for child in node.items:
            visit(child, base, where)

    for doc in (rmap.header, *rmap.documents):
        base = doc.each
        if doc.each and doc.each not in dictionary.facts:
            bad.append(f"{doc.name}: collection {doc.each}")
        if doc.when and _abstract(resolve(doc.when, base)) not in dictionary.facts:
            bad.append(f"{doc.name}: {doc.when}")
        for item in doc.items:
            visit(item, base, doc.name)
    return bad


# Facts that stand for one item of a collection ("/primaryFiler/tin" is that filer's "/filers/*/tin").
ALIASES = {"/primaryFiler/": "/filers/*/", "/secondaryFiler/": "/filers/*/"}


def _abstract(path: str) -> str:
    for alias, real in ALIASES.items():
        if path.startswith(alias):
            path = real + path[len(alias):]
    return "/".join("*" if part.startswith("#") else part for part in path.split("/"))


def unverified(rmap: ReturnMap) -> list[str]:
    out = [] if rmap.verified else ["return header and manifest"]
    return out + [d.name for d in rmap.documents if not d.verified]
