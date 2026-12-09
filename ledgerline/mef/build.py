"""Builds the Return XML for one return from the mapping."""
import datetime
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Mapping

from lxml import etree

from ..factgraph import Coll, Graph, Item
from .mapping import Document, Node, ReturnMap


@dataclass(frozen=True)
class Problem:
    document: str
    element: str
    source: str      # the fact or parameter behind the element
    message: str

    def __str__(self) -> str:
        return f"{self.document}/{self.element}: {self.message} ({self.source})"


@dataclass
class Built:
    root: etree._Element
    documents: list[str]                 # the documents included, in order
    problems: list[Problem] = field(default_factory=list)

    @property
    def xml(self) -> bytes:
        return etree.tostring(self.root, xml_declaration=True, encoding="UTF-8", pretty_print=True)


class _Skip(Exception):
    """A value that is legitimately absent."""


class _Bad(Exception):
    """A value that cannot be written in the element's format."""


def _digits(value: Any, parts: tuple[str, ...]) -> str:
    if isinstance(value, Mapping):
        value = "".join(str(value.get(p, "")) for p in parts)
    return re.sub(r"\D", "", str(value))


def _amount(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise _Bad("is not an amount")
    return str(int(Decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP)))


def _text(value: Any) -> str:
    # MeF text types accept a narrow character set; anything else is dropped and runs of spaces closed up.
    text = re.sub(r"\s+", " ", str(value))
    return re.sub(r" +", " ", re.sub(r"[^A-Za-z0-9 #/%&'().,\-@_:]", "", text)).strip()


def _name_control(value: Any) -> str:
    """First four characters of the last name: letters and hyphens only, upper case."""
    letters = re.sub(r"[^A-Za-z\-]", "", str(value)).upper()
    if not letters:
        raise _Bad("has no letters to make a name control from")
    return letters[:4]


def _fixed(value: Any, parts: tuple[str, ...], length: int, what: str) -> str:
    out = _digits(value, parts)
    if len(out) != length:
        raise _Bad(f"is not a {length}-digit {what}")
    return out


def _zip(value: Any) -> str:
    out = _digits(value, ())
    if len(out) not in (5, 9):
        raise _Bad("is not a 5 or 9 digit ZIP code")
    return out


def _date(value: Any) -> str:
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.strftime("%Y-%m-%d")
    return datetime.date.fromisoformat(str(value)).isoformat()


def _timestamp(value: Any) -> str:
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None:
            raise _Bad("needs a time zone")
        text = value.replace(microsecond=0).isoformat()
        return text
    return str(value)


def _boolean(value: Any) -> str:
    if not isinstance(value, bool):
        raise _Bad("is not yes or no")
    return "true" if value else "false"


def _checkbox(value: Any) -> str:
    if value is not True:
        raise _Skip()
    return "X"


FORMATS = {
    "text": _text,
    "amount": _amount,
    "decimal": lambda v: format(Decimal(v), "f"),
    "int": lambda v: str(int(v)),
    "ssn": lambda v: _fixed(v, ("area", "group", "serial"), 9, "SSN"),
    "ein": lambda v: _fixed(v, ("prefix", "serial"), 9, "EIN"),
    "phone": lambda v: _fixed(v, ("areaCode", "officeCode", "lineNumber"), 10, "phone number"),
    "zip": _zip,
    "date": _date,
    "timestamp": _timestamp,
    "boolean": _boolean,
    "checkbox": _checkbox,
    "name_control": _name_control,
}


class Builder:
    def __init__(self, rmap: ReturnMap, graph: Graph, params: Mapping[str, Any]):
        self.rmap, self.graph, self.params = rmap, graph, dict(params)
        self.ns = "{%s}" % rmap.namespace
        self.problems: list[Problem] = []
        self.doc = ""

    # -- values

    def _lookup(self, path: str, base: str) -> tuple[Any, bool]:
        """(value, known). A fact that is incomplete or absent is not known."""
        full = path if path.startswith("/") else f"{base}/{path}"
        try:
            r = self.graph.result(full)
        except Exception:
            return None, False
        if not (r.complete and r.has_value):
            return None, False
        return r.value, True

    def _true(self, path: str, base: str) -> bool:
        value, known = self._lookup(path, base)
        return known and value is True

    def _ids(self, collection: str, base: str) -> list[str]:
        value, known = self._lookup(collection, base)
        if not known:
            return []
        if isinstance(value, Coll):
            return list(value.ids)
        return [v.id if isinstance(v, Item) else str(v) for v in value]

    def _leaf_text(self, node: Node, base: str, where: str = "") -> str | None:
        source = node.fact or node.param or "fixed text"
        try:
            if node.value:
                return node.value
            if node.param:
                if self.params.get(node.param) in (None, ""):
                    raise _Skip()
                value = self.params[node.param]
            else:
                value, known = self._lookup(node.fact, base)
                if not known:
                    raise _Skip()
            if node.part:
                value = value.get(node.part) if isinstance(value, Mapping) else getattr(value, node.part, None)
                if value in (None, ""):
                    raise _Skip()
            if node.omit == "zero" and isinstance(value, (int, Decimal)) and not isinstance(value, bool) and value == 0:
                return None
            if node.omit == "false" and value is False:
                return None
            if node.type == "code":
                key = "true" if value is True else "false" if value is False else str(value)
                if key not in node.codes:
                    raise _Bad(f"has no code for {key!r}")
                text = node.codes[key]
            else:
                text = FORMATS[node.type](value)
            if node.type == "text" and node.max and len(text) > node.max:
                text = text[:node.max].rstrip()
            if text == "":
                if node.omit == "empty":
                    return None
                raise _Skip()
            return text
        except _Skip:
            if node.required:
                self.problems.append(Problem(self.doc, where or node.xml, source, "is required and has no value"))
            return None
        except (_Bad, ValueError, ArithmeticError, TypeError) as e:
            self.problems.append(Problem(self.doc, where or node.xml, source, str(e) or "cannot be written"))
            return None

    # -- elements

    def _emit(self, parent: etree._Element, node: Node, base: str, where: str = "") -> None:
        if node.when and not self._true(node.when, base):
            return
        where = f"{where}/{node.xml}" if where else node.xml
        if node.leaf:
            text = self._leaf_text(node, base, where)
            if text is not None:
                etree.SubElement(parent, self.ns + node.xml).text = text
            return
        bases = [base]
        if node.each:
            collection = node.each if node.each.startswith("/") else f"{base}/{node.each}"
            bases = [f"{collection}/#{i}" for i in self._ids(node.each, base)]
        for b in bases:
            el = etree.Element(self.ns + node.xml, dict(node.attrs))
            for child in node.items:
                self._emit(el, child, b, where)
            if len(el) or node.attrs:      # an empty container is left out
                parent.append(el)

    def document(self, doc: Document, base: str = "") -> etree._Element:
        self.doc = doc.name
        el = etree.Element(self.ns + doc.name, dict(doc.attrs))
        for item in doc.items:
            self._emit(el, item, base)
        return el

    def build(self) -> Built:
        a = self.rmap.attributes
        root = etree.Element(self.ns + self.rmap.root, {a["return_version"]: self.rmap.return_version},
                             nsmap={None: self.rmap.namespace})
        header = self.document(self.rmap.header)
        header.set(a["binary_attachment_count"], "0")
        root.append(header)
        data = etree.SubElement(root, self.ns + "ReturnData")
        included: list[str] = []
        for doc in self.rmap.documents:
            if doc.when and not self._true(doc.when, ""):
                continue
            bases = [f"{doc.each}/#{i}" for i in self._ids(doc.each, "")] if doc.each else [""]
            for b in bases:
                el = self.document(doc, b)
                el.set(a["document_id"], f"{doc.name}-{sum(1 for d in included if d == doc.name) + 1:04d}")
                data.append(el)
                included.append(doc.name)
        data.set(a["document_count"], str(len(included)))
        return Built(root=root, documents=included, problems=self.problems)


def build_return(rmap: ReturnMap, graph: Graph, params: Mapping[str, Any]) -> Built:
    """`params` carries what is not a tax fact: softwareId, softwareVersion, returnTimestamp, ..."""
    return Builder(rmap, graph, params).build()


def build_manifest(rmap: ReturnMap, graph: Graph, params: Mapping[str, Any]) -> Built:
    b = Builder(rmap, graph, params)
    root = b.document(rmap.manifest)
    out = etree.Element(root.tag, dict(root.attrib), nsmap={None: rmap.namespace})
    out.extend(list(root))
    return Built(root=out, documents=[rmap.manifest.name], problems=b.problems)
