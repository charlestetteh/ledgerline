"""A fact-graph engine that reads the IRS Direct File "fact dictionary" XML format.

This is a Python port of the evaluation model in Direct File's Scala Fact Graph
(public domain / CC0). The pieces that matter:

* Every fact evaluates to a Result: a value that is Complete, a Placeholder
  (a usable value that rests on something not yet entered), or Incomplete.
  A half-entered return therefore never silently produces a final number.
* Facts inside a collection ("/formW2s/*/wages") evaluate once per item. A
  dependency that crosses into a collection yields a vector of Results, and
  operators apply element by element.
* A fact whose value is a collection item ("/secondaryFiler") works as an alias:
  "/secondaryFiler/isBlind" reads that filer's "isBlind".

Operators are implemented one at a time against the Scala source. One that is
not implemented raises UnsupportedOperator naming it; nothing is guessed.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Iterable


# ---------------------------------------------------------------- results

@dataclass(frozen=True)
class Result:
    value: Any
    complete: bool = True
    has_value: bool = True

    def as_placeholder(self) -> "Result":
        return Result(self.value, False) if self.has_value else self


INCOMPLETE = Result(None, False, False)


@dataclass(frozen=True)
class Poison(Result):
    """Stands in for a branch that failed (e.g. divided by zero). The reference engine
    evaluates branches lazily, so the failure only counts if the branch is actually used."""
    error: Exception | None = None


def _use(r: Result) -> Result:
    if isinstance(r, Poison) and r.error is not None:
        raise r.error
    return r


@dataclass(frozen=True)
class Vec:
    """Results for every item of a collection, in collection order."""
    items: tuple[Result, ...]
    complete: bool = True


@dataclass(frozen=True)
class Coll:
    """A collection value: the path the items live under, and their ids in order."""
    base: tuple[str, ...]
    ids: tuple[str, ...]


@dataclass(frozen=True)
class Item:
    """One item of a collection. Two items are equal when their ids are."""
    base: tuple[str, ...] = field(compare=False)
    id: str = ""

    @property
    def path(self) -> tuple[str, ...]:
        return self.base + ("#" + self.id,)


class Incomplete(Exception):
    """A fact has no usable value because a needed input has not been entered."""

    def __init__(self, path: str):
        super().__init__(f"incomplete: {path}")
        self.path = path


class UnsupportedOperator(Exception):
    def __init__(self, op: str, path: str = "?"):
        super().__init__(f"operator <{op}> is not implemented (needed by {path})")
        self.op = op


class UnknownFact(KeyError):
    pass


# ------------------------------------------------------------- dictionary

@dataclass(frozen=True)
class FactDef:
    path: str  # abstract path, e.g. "/filers/*/age"
    module: str
    name: str
    writable: ET.Element | None  # the type element under <Writable>
    derived: ET.Element | None  # the expression element under <Derived>
    placeholder: ET.Element | None  # the expression element under <Placeholder>
    export_mef: bool
    limits: tuple[tuple[str, str], ...] = ()  # (Min | Max | Match | MaxLength | MinLength, literal text)
    description: str = ""

    @property
    def writable_type(self) -> str | None:
        return self.writable.tag if self.writable is not None else None


def _only(el: ET.Element | None) -> ET.Element | None:
    return el[0] if el is not None and len(el) else None


class FactDictionary:
    def __init__(self) -> None:
        self.facts: dict[str, FactDef] = {}

    @classmethod
    def load(cls, *sources: Path | str) -> "FactDictionary":
        """Load every *.xml module from the given directories or files."""
        d = cls()
        for src in sources:
            p = Path(src)
            for f in sorted(p.glob("*.xml")) if p.is_dir() else [p]:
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
            if path in self.facts:
                raise ValueError(f"duplicate fact {path} in {module}")
            export = fact.find("Export")
            self.facts[path] = FactDef(
                path=path,
                module=module,
                name=(fact.findtext("Name") or "").strip(),
                writable=_only(fact.find("Writable")),
                derived=_only(fact.find("Derived")),
                placeholder=_only(fact.find("Placeholder")),
                export_mef=(export is not None and export.get("mef") == "true"),
                limits=tuple((lim.get("type", ""), (lim[0].text or "").strip())
                             for lim in fact.findall("Writable/Limit") if len(lim)),
                description=" ".join((fact.findtext("Description") or "").split()),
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
               "Dividend", "Divisors", "Multiplicand", "Rate", "EnumOption",
               "Condition", "Value", "Input", "Allow", "Options", "Collection", "Index",
               "FirstName", "MiddleInitial", "LastName", "Suffix"}


# ---------------------------------------------------------------- numbers

CENT = Decimal("0.01")


class Rational(Fraction):
    """A fraction that remembers how it was written: Direct File does not simplify
    a literal such as 50/50, and StepwiseMultiply depends on that."""
    raw: tuple[int, int]

    def __new__(cls, text: str) -> "Rational":
        self = super().__new__(cls, text)
        n, d = text.split("/")
        self.raw = (int(n), int(d))
        return self


def _raw(r: Fraction) -> tuple[int, int]:
    return getattr(r, "raw", (r.numerator, r.denominator))


def dollar(v: Any) -> Decimal:
    """Dollar: two decimal places, banker's rounding, as in Direct File's Dollar type."""
    if isinstance(v, Fraction):
        # Direct File converts a Rational to a Dollar through a 32-bit float.
        import struct
        f = struct.unpack("f", struct.pack("f", v.numerator))[0] / v.denominator
        v = Decimal(repr(f))
    elif not isinstance(v, Decimal):
        v = Decimal(str(v))
    return v.quantize(CENT, rounding=ROUND_HALF_EVEN)


def _is_dollar(v: Any) -> bool:
    return isinstance(v, Decimal)


def _add(a: Any, b: Any) -> Any:
    if _is_dollar(a) or _is_dollar(b):
        return dollar(dollar(a) + dollar(b))
    return a + b


def _sub(a: Any, b: Any) -> Any:
    if _is_dollar(a) or _is_dollar(b):
        return dollar(dollar(a) - dollar(b))
    return a - b


def _mul(a: Any, b: Any) -> Any:
    if isinstance(a, Fraction) and _is_dollar(b):
        a, b = b, a
    if _is_dollar(a) and isinstance(b, Fraction):
        return dollar(dollar(a * b.numerator) / b.denominator)
    if _is_dollar(a) or _is_dollar(b):
        return dollar(dollar(a) * dollar(b))
    return a * b


def _div(a: Any, b: Any) -> Any:
    if _is_dollar(a) and isinstance(b, Fraction):
        return dollar(dollar(a * b.denominator) / b.numerator)
    if isinstance(a, Fraction) and _is_dollar(b):
        return dollar(dollar(a.numerator) / dollar(b * a.denominator))
    if _is_dollar(a) or _is_dollar(b):
        return dollar(dollar(a) / dollar(b))
    return Fraction(a) / Fraction(b)


def _cmp_pair(a: Any, b: Any) -> tuple[Any, Any]:
    if _is_dollar(a) != _is_dollar(b) and isinstance(a, (int, Fraction, Decimal)) \
            and isinstance(b, (int, Fraction, Decimal)) \
            and not isinstance(a, bool) and not isinstance(b, bool):
        return dollar(a), dollar(b)
    return a, b


_COMPARE: dict[str, Callable[[Any, Any], bool]] = {
    "Equal": lambda a, b: a == b,
    "NotEqual": lambda a, b: a != b,
    "GreaterThan": lambda a, b: a > b,
    "GreaterThanOrEqual": lambda a, b: a >= b,
    "LessThan": lambda a, b: a < b,
    "LessThanOrEqual": lambda a, b: a <= b,
}

_LITERALS = {"Dollar", "Int", "Rational", "Day", "Days", "String", "Enum", "Boolean", "True", "False"}

SUPPORTED = set(_COMPARE) | _LITERALS | {
    "Dependency", "Add", "Subtract", "Multiply", "Divide", "Switch", "All", "Any",
    "Not", "LesserOf", "GreaterOf", "Round", "IsComplete", "Count", "CollectionSum",
    "CollectionSize", "Filter", "Find", "LinkedItems", "StepwiseMultiply", "Minimum", "Maximum",
    "Paste", "AsString", "AsDecimalString", "EIN", "Today", "IndexOf",
    "FirstNCollectionItems", "TruncateNameForMeF", "StripChars", "Trim", "ToUpper", "TruncateCents", "Length", "RoundToInt", "EnumOptions", "EnumOptionsSize", "EnumOptionsContains",
}

# ------------------------------------------------------------------ graph

MaybeVec = Result | Vec
Ctx = tuple[str, ...]


def abstract(path: Iterable[str]) -> str:
    return "/" + "/".join("*" if s.startswith("#") else s for s in path)


def concrete(path: Iterable[str]) -> str:
    return "/" + "/".join(path)


def _split(path: str) -> Ctx:
    return tuple(s for s in path.strip().split("/") if s)


def vectorize(fn: Callable[..., Result], *args: MaybeVec) -> MaybeVec:
    """Apply fn element by element when any argument is a vector."""
    vecs = [a for a in args if isinstance(a, Vec)]
    if not vecs:
        return fn(*args)
    n = len(vecs[0].items)
    if any(len(v.items) != n for v in vecs):
        raise ValueError("vectors of different lengths")
    rows = zip(*[(a.items if isinstance(a, Vec) else (a,) * n) for a in args])
    return Vec(tuple(fn(*row) for row in rows), all(v.complete for v in vecs))


def _strict(op: Callable[..., Any]) -> Callable[..., Result]:
    """Incomplete if any input is; a placeholder if any input is a placeholder."""
    def run(*rs: Result) -> Result:
        if not all(r.has_value for r in rs):
            return INCOMPLETE
        return Result(op(*(r.value for r in rs)), all(r.complete for r in rs))
    return run


class Graph:
    """One return's worth of facts: entered values plus memoised computed values."""

    def __init__(self, dictionary: FactDictionary, values: dict[str, Any] | None = None):
        self.dictionary = dictionary
        self._values: dict[str, Any] = {}
        self._cache: dict[Ctx, MaybeVec] = {}
        self.now: datetime | None = None  # fixed "now" (UTC) for <Today>; None means the real clock
        for k, v in (values or {}).items():
            self.set(k, v)

    # -- entering values

    def set(self, path: str, value: Any) -> None:
        segs = _split(path)
        fact = self._def(segs)
        if fact.writable is None:
            raise ValueError(f"{path} is derived and cannot be entered")
        kind = fact.writable.tag
        if kind == "Dollar":
            value = dollar(value)
        elif kind == "Collection" and not isinstance(value, Coll):
            value = Coll(segs, tuple(value))
        elif kind == "CollectionItem" and not isinstance(value, Item):
            value = Item(_split(fact.writable.get("collection", "")), str(value))
        self._values[concrete(segs)] = value
        self._cache.clear()

    # -- reading values

    def result(self, path: str) -> MaybeVec:
        refs, multiple, complete = self._resolve((), path)
        return self._gather(refs, multiple, complete)

    def get(self, path: str) -> Any:
        """Value of a fact (a list for a collection path); raises Incomplete if it has none."""
        r = self.result(path)
        if isinstance(r, Vec):
            return [self._value(i, path) for i in r.items]
        return self._value(r, path)

    def is_complete(self, path: str) -> bool:
        r = self.result(path)
        if isinstance(r, Vec):
            return r.complete and all(i.complete for i in r.items)
        return r.complete

    @staticmethod
    def _value(r: Result, path: str) -> Any:
        if not r.has_value:
            raise Incomplete(path)
        return r.value

    # -- paths

    def _def(self, segs: Ctx) -> FactDef:
        try:
            return self.dictionary.facts[abstract(segs)]
        except KeyError:
            raise UnknownFact(concrete(segs)) from None

    def _known(self, segs: Ctx) -> bool:
        return abstract(segs) in self.dictionary.facts

    def _resolve(self, ctx: Ctx, path: str) -> tuple[list[tuple[Ctx | None, bool]], bool, bool]:
        """Turn a dependency path into concrete fact paths.

        Returns ([(path, ok)], is_vector, complete). A None path stands for a fact
        that cannot be reached because an alias on the way has no value; ok is
        False when an alias on the way was only a placeholder.
        """
        path = path.strip()
        cur: list[tuple[Ctx | None, bool]] = [(() if path.startswith("/") else ctx, True)]
        multiple, vec_complete = False, True
        for seg in _split(path):
            nxt: list[tuple[Ctx | None, bool]] = []
            for p, ok in cur:
                if p is None:
                    nxt.append((None, False))
                elif seg == "..":
                    nxt.append((p[:-1], ok))
                elif seg == "*":
                    multiple = True
                    r = self._fact(p)
                    if isinstance(r, Vec):
                        raise UnsupportedOperator("nested collection path", path)
                    if not r.has_value:
                        vec_complete = False
                        continue
                    vec_complete = vec_complete and r.complete
                    coll: Coll = r.value
                    nxt.extend((coll.base + ("#" + i,), ok) for i in coll.ids)
                else:
                    child = p + (seg,)
                    if not self._known(child) and self._known(p):
                        # p is an alias for a collection item: follow it.
                        r = self._fact(p)
                        if isinstance(r, Result) and r.has_value and isinstance(r.value, Item):
                            target = self._item_path(r.value)
                            nxt.append((target + (seg,), ok and r.complete) if target is not None
                                       else (None, False))
                            continue
                        if isinstance(r, Result) and not r.has_value:
                            nxt.append((None, False))
                            continue
                    nxt.append((child, ok))
            cur = nxt
        return cur, multiple, vec_complete

    def _item_path(self, item: Item) -> Ctx | None:
        """Where an item's facts live: under the writable collection behind any filter.
        None when the item is not (or no longer) a member of its collection."""
        if not self._known(item.base):
            return item.path
        r = self._fact(item.base)
        if not (isinstance(r, Result) and r.has_value and isinstance(r.value, Coll)):
            return None
        if item.id not in r.value.ids:
            return None
        return r.value.base + ("#" + item.id,)

    def _gather(self, refs: list[tuple[Ctx | None, bool]], multiple: bool,
                complete: bool) -> MaybeVec:
        out: list[Result] = []
        for p, ok in refs:
            r: MaybeVec = INCOMPLETE if p is None else self._fact(p)
            for one in (r.items if isinstance(r, Vec) else (r,)):
                out.append(one if ok else one.as_placeholder())
            if isinstance(r, Vec):
                multiple, complete = True, complete and r.complete
        if multiple:
            return Vec(tuple(out), complete)
        return out[0]

    # -- evaluation

    def _fact(self, segs: Ctx) -> MaybeVec:
        if segs in self._cache:
            return self._cache[segs]
        if segs and segs[-1].startswith("#"):
            r = Result(Item(segs[:-1], segs[-1][1:]))
        elif not self._known(segs):
            r = self._extract(segs)
        else:
            fact = self._def(segs)
            if fact.writable is not None:
                key = concrete(segs)
                if key in self._values:
                    r = Result(self._values[key])
                elif fact.placeholder is not None:
                    r = _map(self._eval(fact.placeholder, segs), Result.as_placeholder)
                else:
                    r = INCOMPLETE
            elif fact.derived is not None:
                r = self._eval(fact.derived, segs)
                if fact.placeholder is not None:
                    default = fact.placeholder
                    r = vectorize(lambda a, b: a if a.has_value else b.as_placeholder(),
                                  r, self._eval(default, segs))
            else:
                r = INCOMPLETE
        self._cache[segs] = r
        return r

    def _extract(self, segs: Ctx) -> MaybeVec:
        """A component of a parent value, e.g. /filers/#id/dateOfBirth/year."""
        if not segs or not self._known(segs[:-1]):
            raise UnknownFact(concrete(segs))
        field = segs[-1]

        def pick(r: Result) -> Result:
            if not r.has_value:
                return INCOMPLETE
            v = r.value
            if isinstance(v, date) and field in ("year", "month", "day"):
                return Result(getattr(v, field), r.complete)
            if isinstance(v, dict) and field == "foreignAddress" and "city" in v:
                return Result(v.get("country", _USA) != _USA, r.complete)
            if isinstance(v, dict) and field == "streetAddressLine2" and "city" in v:
                return Result(v.get(field, ""), r.complete)
            if isinstance(v, dict) and field in v:
                return Result(v[field], r.complete)
            if isinstance(v, dict) and field in _TIN_TESTS and "area" in v:
                return Result(_TIN_TESTS[field](v), r.complete)
            raise UnknownFact(concrete(segs))
        return _map(self._fact(segs[:-1]), pick)

    def _eval(self, el: ET.Element, ctx: Ctx) -> MaybeVec:
        tag = el.tag
        kids = list(el)
        text = (el.text or "").strip()
        ev = lambda child: self._eval(child, ctx)  # noqa: E731

        if tag == "Dependency":
            refs, multiple, complete = self._resolve(ctx, el.get("path", ""))
            return self._gather(refs, multiple, complete)
        if tag == "Dollar":
            return Result(dollar(text))
        if tag == "Int":
            return Result(int(text))
        if tag == "Rational":
            return Result(Rational(text))
        if tag == "Day":
            return Result(date.fromisoformat(text))
        if tag == "Days":
            return Result(timedelta(days=int(text)))
        if tag in ("String", "Enum"):
            return Result(text)
        if tag == "Boolean":
            return Result(text.lower() == "true")
        if tag == "True":
            return Result(True)
        if tag == "False":
            return Result(False)

        if tag in ("Add", "Multiply"):
            return self._reduce(_add if tag == "Add" else _mul, [ev(k) for k in kids])
        if tag == "Subtract":
            return self._reduce(_sub, [ev(el.find("Minuend")[0])]
                                + [ev(k) for k in el.find("Subtrahends")])
        if tag == "Divide":
            return self._reduce(_div, [ev(el.find("Dividend")[0])]
                                + [ev(k) for k in el.find("Divisors")])
        if tag in ("LesserOf", "GreaterOf"):
            pick = min if tag == "LesserOf" else max
            return self._reduce(lambda a, b: pick(*_cmp_pair(a, b)), [ev(k) for k in kids])
        if tag in _COMPARE:
            op = _COMPARE[tag]
            return vectorize(_strict(lambda a, b: op(*_cmp_pair(a, b))),
                             ev(el.find("Left")[0]), ev(el.find("Right")[0]))
        if tag == "Not":
            return vectorize(_strict(lambda a: not a), ev(kids[0]))
        if tag == "Round":
            return vectorize(_strict(_round), ev(kids[0]))
        if tag == "IsComplete":
            return _map(ev(kids[0]), lambda r: Result(r.complete))
        if tag == "StepwiseMultiply":
            return vectorize(
                _strict(lambda x, y: dollar(int(x) // _raw(y)[1] * _raw(y)[0])),
                ev(el.find("Multiplicand")[0]), ev(el.find("Rate")[0]))
        if tag in ("All", "Any"):
            return self._all_any(kids, ctx, short=(tag == "Any"))
        if tag == "Switch":
            return self._switch(el, ctx)
        if tag in ("Count", "CollectionSum", "Minimum", "Maximum"):
            return self._aggregate(tag, ev(kids[0]))
        if tag == "StripChars":
            return vectorize(_strict(lambda text, allow: re.sub("[^" + _java_class(allow) + "]", "", text)),
                             ev(el.find("Input")[0]), ev(el.find("Allow")[0]))
        if tag == "Trim":
            return vectorize(_strict(lambda t: re.sub(" +", " ", t).strip()), ev(kids[0]))
        if tag == "ToUpper":
            return vectorize(_strict(str.upper), ev(kids[0]))
        if tag == "TruncateCents":
            return vectorize(_strict(_truncate_cents), ev(kids[0]))
        if tag == "Paste":
            sep = el.get("sep", " ")
            return self._reduce(lambda a, b: b if a == "" else a if b == "" else f"{a}{sep}{b}",
                                [ev(k) for k in kids])
        if tag == "AsString":
            return vectorize(_strict(_as_string), ev(kids[0]))
        if tag == "AsDecimalString":
            scale = Decimal(1).scaleb(-int(el.get("scale", "2")))
            return vectorize(_strict(lambda r: str(
                (Decimal(r.numerator) / Decimal(r.denominator)).quantize(scale, ROUND_HALF_UP))),
                ev(kids[0]))
        if tag == "EIN":
            return Result({"prefix": text[:2], "serial": text[2:]})
        if tag == "Today":
            off = ev(kids[0])
            hours = off.value if isinstance(off, Result) and off.has_value else 0
            now = self.now or datetime.now(timezone.utc)
            return Result((now + timedelta(hours=hours)).date())
        if tag == "IndexOf":
            def index_of(c: Result, i: Result) -> Result:
                if not c.has_value or not i.has_value or not 0 <= i.value < len(c.value.ids):
                    return INCOMPLETE
                return Result(Item(c.value.base, c.value.ids[i.value]))
            return vectorize(index_of, ev(el.find("Collection")[0]), ev(el.find("Index")[0]))
        if tag == "FirstNCollectionItems":
            return vectorize(_strict(lambda c, n: Coll(c.base, c.ids[:n])),
                             ev(el.find("Collection")[0]), ev(el.find("Count")[0]))
        if tag == "TruncateNameForMeF":
            def name(*rs: Result) -> Result:
                return Result(_mef_name(*[r.value if r.has_value else None for r in rs]),
                              rs[0].complete and rs[2].complete)
            return vectorize(name, *[ev(el.find(k)[0]) for k in
                                     ("FirstName", "MiddleInitial", "LastName", "Suffix")])
        if tag == "Length":
            return vectorize(_strict(len), ev(kids[0]))
        if tag == "RoundToInt":
            return vectorize(_strict(lambda v: int(_round(v))), ev(kids[0]))
        if tag == "EnumOptions":
            return self._enum_options(el, ctx)
        if tag == "EnumOptionsSize":
            return vectorize(_strict(len), ev(kids[0]))
        if tag == "EnumOptionsContains":
            return vectorize(_strict(lambda opts, v: v is None or v in opts),
                             ev(el.find("Options")[0]), ev(el.find("Value")[0]))
        if tag == "CollectionSize":
            return vectorize(_strict(lambda c: len(c.ids)), ev(kids[0]))
        if tag in ("Filter", "Find"):
            return self._collect(tag, el, ctx)
        if tag == "LinkedItems":
            return self._linked(el, ctx)
        raise UnsupportedOperator(tag, abstract(ctx))

    @staticmethod
    def _reduce(op: Callable[[Any, Any], Any], args: list[MaybeVec]) -> MaybeVec:
        def run(*rs: Result) -> Result:
            if not all(r.has_value for r in rs):
                return INCOMPLETE
            value = rs[0].value
            for r in rs[1:]:
                value = op(value, r.value)
            return Result(value, all(r.complete for r in rs))
        return vectorize(run, *args)

    def _try(self, el: ET.Element, ctx: Ctx) -> MaybeVec:
        try:
            return self._eval(el, ctx)
        except ArithmeticError as e:
            return Poison(None, False, False, e)

    def _all_any(self, kids: list[ET.Element], ctx: Ctx, short: bool) -> MaybeVec:
        """All (short=False) / Any (short=True). A complete deciding value wins outright."""
        def run(*thunks: Callable[[], Result]) -> Result:
            acc: Result | None = None
            for th in thunks:
                r = _use(th())
                if r.has_value and r.complete and r.value is short:
                    return Result(short)
                if acc is None:
                    acc = r
                elif not r.has_value or not acc.has_value:
                    acc = INCOMPLETE
                else:
                    v = (acc.value or r.value) if short else (acc.value and r.value)
                    acc = Result(v, acc.complete and r.complete)
            return acc if acc is not None else INCOMPLETE

        # Every child is evaluated, as in the reference engine, so that the shape of the
        # result (one value or one per collection item) never depends on short-circuiting.
        done = [self._try(k, ctx) for k in kids]
        return vectorize(lambda *rs: run(*[(lambda r=r: r) for r in rs]), *done)

    def _switch(self, el: ET.Element, ctx: Ctx) -> MaybeVec:
        cases = [(c.find("When")[0], c.find("Then")[0]) for c in el.findall("Case")]

        def run(pairs: list[tuple[Result, Callable[[], Result]]]) -> Result:
            complete = True
            for when, then in pairs:
                _use(when)
                complete = complete and when.complete
                if when.has_value and when.value is True:
                    r = _use(then())
                    return r if complete else r.as_placeholder()
            return INCOMPLETE

        whens = [self._try(w, ctx) for w, _ in cases]
        thens = [self._try(t, ctx) for _, t in cases]
        n = len(cases)
        return vectorize(
            lambda *rs: run([(rs[i], (lambda r=rs[n + i]: r)) for i in range(n)]),
            *whens, *thens)

    @staticmethod
    def _aggregate(tag: str, arg: MaybeVec) -> Result:
        items = arg.items if isinstance(arg, Vec) else (arg,)
        complete = arg.complete if isinstance(arg, Vec) else True
        if tag in ("Minimum", "Maximum"):
            if not items or not all(r.has_value for r in items):
                return INCOMPLETE
            pick = min if tag == "Minimum" else max
            return Result(pick(r.value for r in items), all(r.complete for r in items))
        total: Any = 0 if tag == "Count" else None
        for r in items:
            if not r.has_value:
                return INCOMPLETE
            if tag == "Count":
                total += 1 if r.value else 0
            else:
                total = r.value if total is None else _add(total, r.value)
            complete = complete and r.complete
        if total is None:
            total = dollar(0)
        return Result(total, complete)

    def _enum_options(self, el: ET.Element, ctx: Ctx) -> Result:
        """The option values whose conditions hold; incomplete if any condition is."""
        out: list[str] = []
        for opt in el:
            if opt.tag == "String":
                out.append((opt.text or "").strip())
                continue
            cond = self._eval(opt.find("Condition")[0], ctx)
            value = self._eval(opt.find("Value")[0], ctx)
            if isinstance(cond, Vec) or isinstance(value, Vec):
                raise UnsupportedOperator("EnumOptions over a vector", abstract(ctx))
            if not cond.complete or not value.complete:
                return INCOMPLETE
            if cond.value is True:
                out.append(value.value)
        return Result(tuple(out))

    def _collect(self, tag: str, el: ET.Element, ctx: Ctx) -> Result:
        found, _, complete = self._resolve(ctx, el.get("path", "").rstrip("/") + "/*")
        if any(p is None for p, _ in found):
            return INCOMPLETE
        refs: list[Ctx] = [p for p, _ in found if p is not None]
        tests = [self._eval(el[0], p) for p in refs]
        if any(isinstance(t, Vec) for t in tests):
            raise UnsupportedOperator(f"{tag} over a vector condition", abstract(ctx))
        hits = [p for p, t in zip(refs, tests) if t.has_value and t.value is True]
        if tag == "Find":
            if not hits:
                return INCOMPLETE
            return Result(Item(hits[0][:-1], hits[0][-1][1:]))
        base = refs[0][:-1] if refs else self._coll_base(ctx, el.get("path", ""))
        return Result(Coll(base, tuple(p[-1][1:] for p in hits)),
                      complete and all(t.complete for t in tests))

    def _linked(self, el: ET.Element, ctx: Ctx) -> Result:
        """<LinkedItems path="/form1099Necs" link="business" />, evaluated inside a collection
        item: the items of the other collection whose link points at this item. A Ledgerline
        addition; Direct File has no operator for the reverse of a CollectionItem link."""
        owner = next((s[1:] for s in reversed(ctx) if s.startswith("#")), None)
        if owner is None:
            raise UnsupportedOperator("LinkedItems outside a collection item", abstract(ctx))
        path, link = el.get("path", "").rstrip("/"), el.get("link", "")
        found, _, complete = self._resolve((), path + "/*")
        refs: list[Ctx] = [p for p, _ in found if p is not None]
        hits = []
        for p in refs:
            r = self._fact(p + (link,))
            if not (isinstance(r, Result) and r.has_value and isinstance(r.value, Item)):
                complete = False  # a form not yet assigned to anything
            elif r.value.id == owner:
                hits.append(p)
        base = refs[0][:-1] if refs else self._coll_base((), path)
        return Result(Coll(base, tuple(p[-1][1:] for p in hits)), complete)

    def _coll_base(self, ctx: Ctx, path: str) -> Ctx:
        found, _, _ = self._resolve(ctx, path)
        first = found[0][0] if found else None
        r = self._fact(first) if first is not None else INCOMPLETE
        if isinstance(r, Result) and r.has_value and isinstance(r.value, Coll):
            return r.value.base
        return first or ()


_USA = "United States of America"


def _java_class(allow: str) -> str:
    """Direct File builds "[^" + allow + "]" as a Java regex, where nested [..] are unions.
    Python has no nested classes, so drop the inner brackets (escaped ones stay)."""
    return re.sub(r"(?<!\\)[\[\]]", "", allow)


def _as_string(v: Any) -> str:
    if isinstance(v, dict):
        if "email" in v:
            return v["email"]
        if "area" in v:
            return f"{v['area']}-{v['group']}-{v['serial']}"
        if "prefix" in v:
            return f"{v['prefix']}-{v['serial']}"
    return str(v)


def _mef_name(first: str | None, middle: str | None, last: str | None, suffix: str | None) -> str:
    def join(*parts: str | None) -> str:
        return " ".join(p.strip() for p in parts if p is not None and p.strip() != "")
    initial = (first or "")[:1] or None
    abbreviated = join(initial, last, suffix)
    options = [join(first, middle, last, suffix), join(first, last, suffix), abbreviated,
               abbreviated[:34]]
    return next(o for o in options if len(o) <= 35).strip()


def _is_itin(t: dict[str, str]) -> bool:
    g = int(t["group"])
    return t["area"].startswith("9") and (
        g == 0 or 50 <= g <= 65 or 70 <= g <= 88 or 90 <= g <= 92 or 94 <= g <= 99)


_TIN_TESTS: dict[str, Callable[[dict[str, str]], bool]] = {
    # allowAllZeros (000-00-0000 for a pending SSN) is not modelled yet.
    "isSSN": lambda t: not (t["area"].startswith("9") or t["serial"] == "0000"),
    "isITIN": _is_itin,
    "isATIN": lambda t: t["area"].startswith("9") and t["group"] == "93",
}


def _map(r: MaybeVec, fn: Callable[[Result], Result]) -> MaybeVec:
    if isinstance(r, Vec):
        return Vec(tuple(fn(i) for i in r.items), r.complete)
    return fn(r)


def _truncate_cents(r: Fraction) -> Fraction:
    cents = (Decimal(r.numerator) / Decimal(r.denominator)).quantize(CENT, rounding=ROUND_DOWN)
    return Fraction(cents)


def _round(v: Any) -> Any:
    if isinstance(v, Fraction):
        v = Decimal(v.numerator) / Decimal(v.denominator)
    return dollar(Decimal(v).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
