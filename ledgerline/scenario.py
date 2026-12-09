"""Load a Direct File scenario (a saved set of entered facts) into a Graph."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from .factgraph import Coll, FactDictionary, Graph, Item, UnknownFact, _split


def _unwrap(kind: str, item: Any, path: str, dictionary: FactDictionary) -> Any:
    if kind in ("BooleanWrapper", "IntWrapper", "StringWrapper"):
        return item
    if kind == "DollarWrapper":
        return Decimal(str(item))
    if kind == "EnumWrapper":
        return item["value"][0]
    if kind in ("MultiEnumWrapper", "MultEnumWrapper"):
        return frozenset(item.get("values", item.get("value", ())))
    if kind == "DayWrapper":
        return date.fromisoformat(item["date"])
    if kind == "CollectionWrapper":
        return Coll(_split(path), tuple(item["items"]))
    if kind == "CollectionItemWrapper":
        return str(item["id"])
    return item  # address, TIN, EIN, phone, ... kept as the raw mapping


def load_scenario(dictionary: FactDictionary, file: Path | str) -> tuple[Graph, list[str]]:
    """Returns the graph and the list of entered paths the dictionary does not define."""
    facts = json.loads(Path(file).read_text())["facts"]
    g = Graph(dictionary)
    skipped: list[str] = []
    for path, wrapped in facts.items():
        kind = wrapped["$type"].rsplit(".", 1)[-1]
        try:
            g.set(path, _unwrap(kind, wrapped["item"], path, dictionary))
        except (UnknownFact, ValueError):
            skipped.append(path)
    return g, skipped
