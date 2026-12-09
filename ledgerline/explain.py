"""Where a figure comes from: the facts its rule actually used, one level down.

explain(graph, "/totalTax") lists the facts read by the rule for /totalTax on this return,
following only the branches taken: in a Switch, the conditions tested up to the case that
applied and that case's result. Each listed fact can be explained in turn.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from .factgraph import Coll, Graph, Item, Result, Vec, concrete

Ctx = tuple[str, ...]
_ITEM_SCOPED = {"Filter", "Find"}


@dataclass(frozen=True)
class Input:
    path: str        # concrete path
    name: str
    value: str
    known: bool
    entered: bool    # typed in by the preparer, as opposed to computed


@dataclass(frozen=True)
class Explanation:
    path: str
    name: str
    description: str
    value: str
    known: bool
    entered: bool
    inputs: tuple[Input, ...]


def show(value: Any) -> str:
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, Decimal):
        return f"{value:,.2f}" if value != value.to_integral_value() else f"{value:,.0f}"
    if isinstance(value, Coll):
        return f"{len(value.ids)} item{'' if len(value.ids) == 1 else 's'}"
    if isinstance(value, Item):
        return value.id
    if isinstance(value, dict):
        return " ".join(str(v) for v in value.values() if v not in (None, ""))
    if isinstance(value, (frozenset, tuple, list)):
        return ", ".join(sorted(str(v) for v in value))
    return str(value)


def _value(graph: Graph, segs: Ctx) -> tuple[str, bool]:
    try:
        r = graph._fact(segs)
    except Exception:
        return "cannot be worked out", False
    if isinstance(r, Vec):
        known = r.complete and all(i.complete and i.has_value for i in r.items)
        return ", ".join(show(i.value) for i in r.items if i.has_value) or "none", known
    if not (r.complete and r.has_value):
        return "needs answers", False
    return show(r.value), True


def explain(graph: Graph, path: str, limit: int = 60) -> Explanation:
    refs, _multiple, _complete = graph._resolve((), path)
    targets = [p for p, _ok in refs if p is not None]
    if len(targets) != 1 or not graph._known(targets[0]):
        raise KeyError(path)
    target = targets[0]
    d = graph._def(target)
    found: dict[Ctx, None] = {}

    def dependency(text: str, ctx: Ctx) -> None:
        try:
            deps, _m, _c = graph._resolve(ctx, text)
        except Exception:
            return
        for p, _ok in deps:
            if p is None or len(found) >= limit:
                continue
            while p and not graph._known(p):      # a part of a structured value: report the whole fact
                p = p[:-1]
            if p and p != target:
                found[p] = None

    def expr(el: ET.Element, ctx: Ctx) -> None:
        tag = el.tag
        if tag == "Dependency":
            dependency(el.get("path", ""), ctx)
        elif tag == "Switch":
            for case in el.findall("Case"):
                when, then = case.find("When")[0], case.find("Then")[0]
                expr(when, ctx)
                try:
                    rw = graph._eval(when, ctx)
                except Exception:
                    return
                if isinstance(rw, Vec):
                    expr(then, ctx)
                    continue
                if not rw.complete:
                    return
                if rw.value is True:
                    expr(then, ctx)
                    return
        elif tag in _ITEM_SCOPED and el.get("path"):
            collection = el.get("path", "")
            dependency(collection, ctx)
            try:
                items, _m, _c = graph._resolve(ctx, collection.rstrip("/") + "/*")
            except Exception:
                items = []
            for p, _ok in items:
                if p is not None:
                    for child in el:
                        expr(child, p)
        else:
            if el.get("path") and tag != "Enum":
                dependency(el.get("path", ""), ctx)
            for child in el:
                expr(child, ctx)

    if d.derived is not None:
        expr(d.derived, target)
    inputs = []
    for p in found:
        dd = graph._def(p)
        text, known = _value(graph, p)
        if not known and dd.writable is not None and concrete(p) not in graph._values:
            text = "not entered"
        inputs.append(Input(concrete(p), dd.name or p[-1], text, known, dd.writable is not None))
    text, known = _value(graph, target)
    return Explanation(concrete(target), d.name or target[-1], d.description, text, known, d.writable is not None,
                       tuple(inputs))
