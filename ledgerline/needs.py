"""Which unanswered entries stand between a return and a computed figure.

missing(graph, "/totalTax") returns the concrete paths of writable facts that have no value and
that the figure is actually waiting on, following only the branches the rules would take:
a Switch stops at the first case it cannot decide, and an All or Any that is already decided
needs nothing more.

With first_only=True an undecided All or Any yields only its first unanswered condition, so the
list reads like an interview: answer, ask again, and questions a "no" makes moot never appear.
"""
import xml.etree.ElementTree as ET

from .factgraph import Graph, Result, Vec, concrete

Ctx = tuple[str, ...]
_ITEM_SCOPED = {"Filter", "Find"}  # operators whose children are evaluated once per collection item


def _complete(r) -> bool:
    if isinstance(r, Vec):
        return r.complete and all(i.complete for i in r.items)
    return r.complete


def missing(graph: Graph, path: str, limit: int = 200, first_only: bool = False) -> list[str]:
    found: dict[str, None] = {}
    seen: set = set()

    def fact(segs: Ctx) -> None:
        if segs in seen or len(found) >= limit:
            return
        seen.add(segs)
        if not graph._known(segs):
            if segs and not segs[-1].startswith("#"):
                fact(segs[:-1])  # a part of a structured value, e.g. /x/tin/isSSN
            return
        if _complete(graph._fact(segs)):
            return
        d = graph._def(segs)
        if d.writable is not None:
            if concrete(segs) not in graph._values:
                found[concrete(segs)] = None
        elif d.derived is not None:
            expr(d.derived, segs)

    def dependency(path_text: str, ctx: Ctx) -> None:
        refs, _multiple, vec_complete = graph._resolve(ctx, path_text)
        unreachable = (not vec_complete) or any(p is None for p, _ in refs)
        for p, _ok in refs:
            if p is not None:
                fact(p)
        if unreachable:
            # Something on the way has no value: an unset collection or an unanswered alias.
            segs: Ctx = () if path_text.strip().startswith("/") else ctx
            for seg in [s for s in path_text.strip().split("/") if s]:
                if seg == "..":
                    segs = segs[:-1]
                    continue
                if seg == "*":
                    break
                segs = segs + (seg,)
                if graph._known(segs) and not _complete(graph._fact(segs)):
                    fact(segs)
                    break

    def expr(el: ET.Element, ctx: Ctx) -> None:
        if len(found) >= limit:
            return
        tag = el.tag
        if tag == "IsComplete":
            return
        try:
            if _complete(graph._eval(el, ctx)):
                return
        except Exception:
            pass  # fall through and look at the parts
        if tag == "Dependency":
            dependency(el.get("path", ""), ctx)
        elif tag == "Switch":
            for case in el.findall("Case"):
                when, then = case.find("When")[0], case.find("Then")[0]
                rw = graph._eval(when, ctx)
                if isinstance(rw, Vec):
                    expr(when, ctx)
                    expr(then, ctx)
                    continue
                if not rw.complete:
                    expr(when, ctx)
                    return
                if rw.value is True:
                    expr(then, ctx)
                    return
        elif tag in ("All", "Any"):
            decider = tag == "Any"
            results = [(child, graph._eval(child, ctx)) for child in el]
            if any(isinstance(r, Result) and r.complete and r.value is decider for _, r in results):
                return
            for child, r in results:
                if not _complete(r):
                    before = len(found)
                    expr(child, ctx)
                    if first_only and len(found) > before:
                        return  # later conditions may never be asked once this one is answered
        elif tag == "LinkedItems":
            collection = el.get("path", "")
            dependency(collection, ctx)
            refs, _m, _c = graph._resolve((), collection.rstrip("/") + "/*")
            for p, _ok in refs:
                if p is not None:
                    fact(p + (el.get("link", ""),))
        elif tag in _ITEM_SCOPED and el.get("path"):
            collection = el.get("path", "")
            dependency(collection, ctx)
            refs, _m, _c = graph._resolve(ctx, collection.rstrip("/") + "/*")
            for p, _ok in refs:
                if p is not None:
                    for child in el:
                        expr(child, p)
        else:
            for child in el:
                expr(child, ctx)

    refs, _multiple, _vc = graph._resolve((), path)
    for p, _ok in refs:
        if p is not None:
            fact(p)
    return list(found)
