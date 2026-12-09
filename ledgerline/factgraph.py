"""A small fact-graph engine that reads the IRS Direct File "fact dictionary" XML format.

Facts are either Writable (entered by the preparer) or Derived (computed from other
facts). A derived fact whose inputs are missing is "incomplete" rather than zero, so
a half-entered return can never silently produce a number.

Only a core subset of the dictionary's operators is implemented so far. An operator
that is not implemented raises UnsupportedOperator naming it; nothing is guessed.
Collections (paths containing "*") and relative paths ("../") are not handled yet.

The semantics here follow the XML format as read; they still have to be checked
operator by operator against the Scala reference implementation in Direct File.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any


class Incomplete(Exception):
    """A fact cannot be computed because an input it needs has not been entered."""

    def __init__(self, path: str):
        super().__init__(f"incomplete: {path}")
        self.path = path


class UnsupportedOperator(Exception):
    def __init__(self, op: str, path: str = "?"):
        super().__init__(f"operator <{op}> is not implemented (needed by {path})")
        self.op = op


class UnknownFact(KeyError):
    pass


@dataclass(frozen=True)
class FactDef:
    path: str
    module: str
    name: str
    writable_type: str | None  # e.g. "Dollar", "Boolean", "Enum"; None for derived
    derived: ET.Element | None  # the single expression element under <Derived>
    export_mef: bool


class FactDictionary:
    def __init__(self) -> None:
        self.facts: dict[str, FactDef] = {}

    @classmethod
    def load(cls, *sources: Path | str) -> "FactDictionary":
        """Load every *.xml module from the given directories or files."""
        d = cls()
        for src in sources:
            p = Path(src)
            files = sorted(p.glob("*.xml")) if p.is_dir() else [p]
            for f in files:
                d._load_module(f.stem, ET.parse(f).getroot())
        return d

    @classmethod
    def from_string(cls, xml: str, module: str = "inline") -> "FactDictionary":
        d = cls()
        d._load_module(module, ET.fromstring(xml))
        return d

    def _load_module(self, module: str, root: ET.Element) -> None:
        for fact in root.iter("Fact"):
            path = fact.get("path")
            if not path:
                continue
            writable = fact.find("Writable")
            derived = fact.find("Derived")
            export = fact.find("Export")
            if path in self.facts:
                raise ValueError(f"duplicate fact {path} in {module}")
            self.facts[path] = FactDef(
                path=path,
                module=module,
                name=(fact.findtext("Name") or "").strip(),
                writable_type=(writable[0].tag if writable is not None and len(writable) else None),
                derived=(derived[0] if derived is not None and len(derived) else None),
                export_mef=(export is not None and export.get("mef") == "true"),
            )

    def operators_used(self, fact: FactDef) -> set[str]:
        if fact.derived is None:
            return set()
        return {el.tag for el in fact.derived.iter()} - _STRUCTURAL

    def dependencies(self, fact: FactDef) -> list[str]:
        if fact.derived is None:
            return []
        return [el.get("path", "") for el in fact.derived.iter("Dependency")]


_STRUCTURAL = {"Case", "When", "Then", "Left", "Right", "Minuend", "Subtrahends",
               "Dividend", "Divisors"}

_COMPARE = {
    "Equal": lambda a, b: a == b,
    "NotEqual": lambda a, b: a != b,
    "GreaterThan": lambda a, b: a > b,
    "GreaterThanOrEqual": lambda a, b: a >= b,
    "LessThan": lambda a, b: a < b,
    "LessThanOrEqual": lambda a, b: a <= b,
}

SUPPORTED = set(_COMPARE) | {
    "Dependency", "Dollar", "Int", "Boolean", "String", "Rational", "Day", "Enum",
    "True", "False", "Add", "Subtract", "Multiply", "Divide", "Switch", "All", "Any",
    "Not", "LesserOf", "GreaterOf", "Round", "IsComplete", "Count",
}


def _dollar(v: Any) -> Decimal:
    return v if isinstance(v, Decimal) else Decimal(str(v))


class Graph:
    """One return's worth of facts: entered values plus memoised derived values."""

    def __init__(self, dictionary: FactDictionary, values: dict[str, Any] | None = None):
        self.dictionary = dictionary
        self._values: dict[str, Any] = {}
        self._cache: dict[str, Any] = {}
        for k, v in (values or {}).items():
            self.set(k, v)

    def set(self, path: str, value: Any) -> None:
        fact = self._fact(path)
        if fact.writable_type is None:
            raise ValueError(f"{path} is derived and cannot be entered")
        if fact.writable_type == "Dollar":
            value = _dollar(value)
        self._values[path] = value
        self._cache.clear()

    def get(self, path: str) -> Any:
        """Value of a fact; raises Incomplete if a needed input is missing."""
        if path in self._cache:
            return self._cache[path]
        fact = self._fact(path)
        if fact.writable_type is not None:
            if path not in self._values:
                raise Incomplete(path)
            return self._values[path]
        if fact.derived is None:
            raise Incomplete(path)
        value = self._eval(fact.derived, path)
        self._cache[path] = value
        return value

    def is_complete(self, path: str) -> bool:
        try:
            self.get(path)
            return True
        except Incomplete:
            return False

    def explain(self, path: str, _depth: int = 0, _seen: set[str] | None = None) -> str:
        """Indented trace of a fact and everything it was computed from."""
        seen = _seen if _seen is not None else set()
        try:
            shown = repr(self.get(path))
        except Incomplete:
            shown = "(incomplete)"
        line = "  " * _depth + f"{path} = {shown}"
        if path in seen:
            return line
        seen.add(path)
        deps = dict.fromkeys(self.dictionary.dependencies(self._fact(path)))
        return "\n".join([line] + [self.explain(d, _depth + 1, seen) for d in deps])

    def _fact(self, path: str) -> FactDef:
        if "*" in path or path.startswith(".."):
            raise UnsupportedOperator("collection/relative path", path)
        try:
            return self.dictionary.facts[path]
        except KeyError:
            raise UnknownFact(path) from None

    def _eval(self, el: ET.Element, owner: str) -> Any:
        tag = el.tag
        ev = lambda child: self._eval(child, owner)  # noqa: E731
        kids = list(el)
        text = (el.text or "").strip()

        if tag == "Dependency":
            return self.get(el.get("path", ""))
        if tag == "Dollar":
            return Decimal(text)
        if tag == "Int":
            return int(text)
        if tag == "Rational":
            return Fraction(text)
        if tag == "Day":
            return date.fromisoformat(text)
        if tag in ("String", "Enum"):
            return text
        if tag == "Boolean":
            return text.lower() == "true"
        if tag == "True":
            return True
        if tag == "False":
            return False
        if tag == "Add":
            return sum((ev(k) for k in kids[1:]), ev(kids[0]))
        if tag == "Multiply":
            out = ev(kids[0])
            for k in kids[1:]:
                out = _mul(out, ev(k))
            return out
        if tag == "Subtract":
            out = ev(el.find("Minuend")[0])
            for k in el.find("Subtrahends"):
                out = out - ev(k)
            return out
        if tag == "Divide":
            out = ev(el.find("Dividend")[0])
            for k in el.find("Divisors"):
                out = _div(out, ev(k))
            return out
        if tag in _COMPARE:
            return _COMPARE[tag](ev(el.find("Left")[0]), ev(el.find("Right")[0]))
        if tag == "Not":
            return not ev(kids[0])
        if tag == "All":
            # False wins over a missing input; otherwise a missing input is incomplete.
            return self._all_any(kids, owner, stop_on=False)
        if tag == "Any":
            return self._all_any(kids, owner, stop_on=True)
        if tag == "Switch":
            for case in el.findall("Case"):
                if ev(case.find("When")[0]):
                    return ev(case.find("Then")[0])
            raise Incomplete(owner)
        if tag == "LesserOf":
            return min(ev(k) for k in kids)
        if tag == "GreaterOf":
            return max(ev(k) for k in kids)
        if tag == "Round":
            v = ev(kids[0])
            return _dollar(v).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        if tag == "IsComplete":
            try:
                ev(kids[0])
                return True
            except Incomplete:
                return False
        if tag == "Count":
            return 1 if ev(kids[0]) else 0
        raise UnsupportedOperator(tag, owner)

    def _all_any(self, kids: list[ET.Element], owner: str, stop_on: bool) -> bool:
        missing: Incomplete | None = None
        for k in kids:
            try:
                if bool(self._eval(k, owner)) is stop_on:
                    return stop_on
            except Incomplete as e:
                missing = missing or e
        if missing:
            raise missing
        return not stop_on


def _mul(a: Any, b: Any) -> Any:
    if isinstance(a, Fraction) and isinstance(b, Decimal):
        a, b = b, a
    if isinstance(a, Decimal) and isinstance(b, Fraction):
        return a * b.numerator / b.denominator
    return a * b


def _div(a: Any, b: Any) -> Any:
    if isinstance(a, int) and isinstance(b, int):
        return Fraction(a, b)
    return a / b
