"""A new, empty return: the structure every return needs, and nothing that is a tax answer."""
from .factgraph import FactDictionary, Graph

PRIMARY, SECONDARY = "primary", "spouse"


def blank_return(dictionary: FactDictionary) -> Graph:
    g = Graph(dictionary)
    for path, fact in dictionary.facts.items():
        if "*" in path or fact.writable is None:
            continue
        key = path.rsplit("/", 1)[-1]
        if fact.writable_type == "Collection":
            g.set(path, [])
        elif fact.writable_type == "Boolean" and (
                key.endswith("IsDone") or key.startswith(("flowHasSeen", "hasSeen")) or "FeatureFlag" in key):
            g.set(path, True)  # Direct File screen-flow bookkeeping, not tax answers
    g.set("/filers", [PRIMARY, SECONDARY])
    g.set(f"/filers/#{PRIMARY}/isPrimaryFiler", True)
    g.set(f"/filers/#{SECONDARY}/isPrimaryFiler", False)
    return g
