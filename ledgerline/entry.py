"""Entering and saving a return's facts: parse what a screen sends, check it, and turn a whole
return into plain JSON and back.

The engine itself accepts anything (Direct File's saved test returns include deliberately bad
entries). This layer is where the dictionary's <Limit> rules and the shape of each value type
are enforced before a value reaches a real client's return.
"""
import datetime
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from .factgraph import Coll, FactDef, FactDictionary, Graph, Item

_ITEM = re.compile(r"#[^/]+")
STRUCTURED = {  # value type -> required keys, each all digits of the given length (0 = free text)
    "TIN": {"area": 3, "group": 2, "serial": 4},
    "EIN": {"prefix": 2, "serial": 7},
    "PIN": {"pin": 5},
    "IPPIN": {"pin": 6},
    "PhoneNumber": {"areaCode": 3, "officeCode": 3, "lineNumber": 4},
}
ADDRESS_KEYS = ("streetAddress", "streetAddressLine2", "city", "stateOrProvence", "postalCode", "country")


class EntryError(ValueError):
    """A value a screen sent cannot be accepted. The message is fit to show to the preparer."""


def abstract(path: str) -> str:
    return _ITEM.sub("*", path)


def definition(dictionary: FactDictionary, path: str) -> FactDef:
    fact = dictionary.facts.get(abstract(path))
    if fact is None:
        raise EntryError(f"{path} is not a fact")
    if fact.writable is None:
        raise EntryError(f"{path} is computed and cannot be entered")
    return fact


def _digits(text: Any, n: int, what: str) -> str:
    s = re.sub(r"[\s().-]", "", str(text))
    if not (s.isdigit() and len(s) == n):
        raise EntryError(f"{what} needs {n} digits")
    return s


def parse(fact: FactDef, raw: Any) -> Any:
    """Turn JSON-shaped input into the value the engine stores."""
    kind = fact.writable_type
    try:
        if kind == "Boolean":
            if isinstance(raw, bool):
                return raw
            if str(raw).lower() in ("true", "yes", "1"):
                return True
            if str(raw).lower() in ("false", "no", "0"):
                return False
            raise EntryError("answer yes or no")
        if kind == "Dollar":
            value = Decimal(str(raw).replace(",", "").replace("$", "").strip())
            if not value.is_finite():
                raise EntryError("enter an amount")
            return value.quantize(Decimal("0.01"))
        if kind == "Int":
            return int(str(raw).strip())
        if kind == "Day":
            return raw if isinstance(raw, datetime.date) else datetime.date.fromisoformat(str(raw).strip())
        if kind in ("String", "Enum"):
            text = str(raw).strip()
            if not text:
                raise EntryError("enter a value")
            return text
        if kind == "MultiEnum":
            return frozenset(str(x) for x in raw)
        if kind == "Collection":
            ids = [str(x) for x in raw]
            if len(set(ids)) != len(ids) or any(not re.fullmatch(r"[A-Za-z0-9-]+", i) for i in ids):
                raise EntryError("collection item ids must be unique and plain")
            return ids
        if kind == "CollectionItem":
            return raw.id if isinstance(raw, Item) else str(raw)
        if kind in STRUCTURED:
            if isinstance(raw, str):  # one typed string, e.g. "123-00-6789"
                s = _digits(raw, sum(STRUCTURED[kind].values()), kind)
                out, pos = {}, 0
                for key, n in STRUCTURED[kind].items():
                    out[key], pos = s[pos:pos + n], pos + n
                return out
            return {key: _digits(raw.get(key, ""), n, kind) for key, n in STRUCTURED[kind].items()}
        if kind == "Address":
            out = {k: str(raw.get(k, "")).strip() for k in ADDRESS_KEYS if str(raw.get(k, "")).strip()}
            for need in ("streetAddress", "city", "stateOrProvence", "postalCode"):
                if need not in out:
                    raise EntryError("an address needs street, city, state and ZIP code")
            return out
        if kind == "BankAccount":
            routing = _digits(raw.get("routingNumber", ""), 9, "routing number")
            weights = (3, 7, 1) * 3
            if sum(int(d) * w for d, w in zip(routing, weights)) % 10:
                raise EntryError("the routing number's check digit is wrong")
            account = re.sub(r"\s", "", str(raw.get("accountNumber", "")))
            if not re.fullmatch(r"[A-Za-z0-9-]{1,17}", account):
                raise EntryError("the account number has up to 17 letters and digits")
            if raw.get("accountType") not in ("Checking", "Savings"):
                raise EntryError("choose checking or savings")
            return {"accountType": raw["accountType"], "routingNumber": routing, "accountNumber": account}
        if kind == "EmailAddress":
            email = str(raw.get("email", "") if isinstance(raw, dict) else raw).strip()
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                raise EntryError("enter an email address")
            return {"email": email}
    except EntryError:
        raise
    except (InvalidOperation, ValueError, TypeError, AttributeError):
        raise EntryError(f"that is not a valid {kind} value") from None
    raise EntryError(f"values of type {kind} cannot be entered yet")


def check(graph: Graph, path: str, value: Any) -> None:
    """Apply the dictionary's limits to a parsed value. Raises EntryError on the first failure."""
    fact = definition(graph.dictionary, path)
    kind = fact.writable_type
    for limit, text in fact.limits:
        if limit == "Min" and value < Decimal(text):
            raise EntryError(f"cannot be less than {text}")
        if limit == "Max":
            top = datetime.date.fromisoformat(text) if kind == "Day" else Decimal(text)
            if value > top:
                raise EntryError(f"cannot be more than {text}")
        if limit == "MaxLength" and len(value) > int(text):
            raise EntryError(f"cannot be longer than {text} characters")
        if limit == "MinLength" and len(value) < int(text):
            raise EntryError(f"cannot be shorter than {text} characters")
        if limit == "Match" and not _java_regex(text).fullmatch(value):
            raise EntryError("is not in the expected format")
    if kind in ("TIN",) and value["area"] in ("000", "666"):
        raise EntryError("that is not a valid taxpayer identification number")
    if kind in ("PIN",) and value["pin"] == "00000":
        raise EntryError("a PIN cannot be all zeros")
    if kind in ("Enum", "MultiEnum"):
        options = enum_options(graph, path)
        if options is None:
            options = declared_options(graph.dictionary, path)
        chosen = [value] if kind == "Enum" else list(value)
        if options is not None and any(c not in options for c in chosen):
            raise EntryError("is not one of the choices")
    if kind == "CollectionItem":
        target = fact.writable.get("collection", "")
        members = graph._values.get(target)
        if not isinstance(members, Coll) or value not in members.ids:
            raise EntryError("is not an item of " + target)


def _java_regex(pattern: str) -> re.Pattern:
    """The dictionary's patterns are Java regexes; the few constructs used all work in Python,
    except possessive/embedded classes that never appear in <Limit> patterns."""
    return re.compile(pattern)


def enum_options(graph: Graph, path: str) -> list[str] | None:
    """The choices for an Enum fact right now, or None when they cannot be worked out."""
    fact = definition(graph.dictionary, path)
    options_path = fact.writable.get("optionsPath")
    if not options_path:
        return None
    try:
        r = graph.result(options_path)
    except Exception:
        return None
    return list(r.value) if getattr(r, "has_value", False) else None


def declared_options(dictionary: FactDictionary, path: str) -> list[str] | None:
    """Every choice an Enum fact could ever offer, whatever the answers so far. Used when the
    choices on offer depend on answers not yet given, so a preparer is never left with an empty list."""
    fact = definition(dictionary, path)
    options_path = fact.writable.get("optionsPath") or ""
    if options_path.startswith("../"):
        options_path = abstract(path).rsplit("/", 1)[0] + "/" + options_path[3:]
    source = dictionary.facts.get(options_path)
    if source is None or source.derived is None or source.derived.tag != "EnumOptions":
        return None
    out = []
    for opt in source.derived:
        literal = opt if opt.tag == "String" else (opt.find("Value")[0] if opt.find("Value") is not None else None)
        if literal is None or literal.tag != "String":
            return None
        out.append((literal.text or "").strip())
    return out


def enter(graph: Graph, path: str, raw: Any) -> Any:
    """Parse, check and store one value. Returns the stored value."""
    fact = definition(graph.dictionary, path)
    _item_exists(graph, path)
    value = parse(fact, raw)
    check(graph, path, value)
    graph.set(path, value)
    return value


def _item_exists(graph: Graph, path: str) -> None:
    """An entry for a collection item is refused unless the item is in its collection, so a
    stale screen cannot store facts that belong to nothing."""
    parts = path.split("/")
    for n, seg in enumerate(parts):
        if seg.startswith("#"):
            members = graph._values.get("/".join(parts[:n]))
            if not isinstance(members, Coll) or seg[1:] not in members.ids:
                raise EntryError("that item no longer exists; reload the page")


def clear(graph: Graph, path: str) -> None:
    """Remove an entry. Removing a collection item's parent list does not remove the items' facts;
    use remove_item for that."""
    definition(graph.dictionary, path)
    graph._values.pop(path, None)
    graph._cache.clear()


def remove_item(graph: Graph, collection: str, item_id: str) -> None:
    members = graph._values.get(collection)
    if not isinstance(members, Coll) or item_id not in members.ids:
        raise EntryError("no such item")
    prefix = f"{collection}/#{item_id}/"
    for key in [k for k in graph._values if k.startswith(prefix)]:
        del graph._values[key]
    # Links from other items to this one (a 1099-NEC's business) are cleared, so the form is asked
    # about again instead of pointing at something that is gone.
    for key, value in list(graph._values.items()):
        if isinstance(value, Item) and value.id == item_id and "/#" in key:
            fact = graph.dictionary.facts.get(abstract(key))
            if fact is not None and fact.writable is not None and fact.writable.get("collection") == collection:
                del graph._values[key]
    graph.set(collection, [i for i in members.ids if i != item_id])


# ---------------------------------------------------------------- saving and loading

def dump(graph: Graph) -> dict[str, Any]:
    """Every entered fact as JSON-safe data. Computed values are never saved."""
    out: dict[str, Any] = {}
    for path, value in graph._values.items():
        if isinstance(value, Decimal):
            value = str(value)
        elif isinstance(value, datetime.date):
            value = value.isoformat()
        elif isinstance(value, Coll):
            value = list(value.ids)
        elif isinstance(value, Item):
            value = value.id
        elif isinstance(value, frozenset):
            value = sorted(value)
        out[path] = value
    return out


def load(dictionary: FactDictionary, data: dict[str, Any]) -> Graph:
    """Rebuild a return from dump(). Values are parsed by type but not re-checked against limits,
    so a return saved under older rules still opens."""
    graph = Graph(dictionary)
    for path, raw in data.items():
        fact = dictionary.facts.get(abstract(path))
        if fact is None or fact.writable is None:
            continue  # a fact the current rules no longer have; dropped on purpose
        kind = fact.writable_type
        if kind in STRUCTURED or kind in ("Address", "BankAccount", "EmailAddress"):
            graph.set(path, raw)
        else:
            graph.set(path, parse(fact, raw))
    return graph
