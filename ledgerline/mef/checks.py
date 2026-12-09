"""Everything that must be true before a return may be packaged for filing."""
import datetime
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping

from ..factgraph import Coll, Graph
from ..needs import missing
from . import build, mapping, package, schema

# Figures a return must be able to compute before it is filed.
MUST_COMPUTE = ("/agi", "/taxableIncome", "/totalTax", "/totalPayments", "/overpayment", "/balanceDue")
# Facts that mean "do not file this from the software as it stands": (fact, what to tell the preparer)
STOPPERS = (
    ("/selfEmploymentOutOfScope", "Self-employment facts are outside what the software supports."),
    ("/educationCreditProblem", "An education credit was entered but a test for it fails."),
)


class NotReadyToFile(Exception):
    def __init__(self, blockers: list[str]):
        super().__init__("This return cannot be packaged for filing:\n- " + "\n- ".join(blockers))
        self.blockers = blockers


@dataclass
class Submission:
    submission_id: str
    return_xml: bytes
    manifest_xml: bytes
    archive: bytes
    documents: list[str]


def _is(graph: Graph, path: str, test: str) -> bool:
    try:
        r = graph.result(path)
    except Exception:
        return False
    if not r.has_value:
        return False
    v = r.value
    if test == "true":
        return v is True
    if test == "nonzero":
        return isinstance(v, (int, Decimal)) and not isinstance(v, bool) and v != 0
    if test == "any":
        return bool(v.ids) if isinstance(v, Coll) else bool(v)
    raise ValueError(f"unknown test {test!r}")


def forms_needed(rmap: mapping.ReturnMap, graph: Graph) -> list[str]:
    """Forms this return calls for that the mapping cannot write yet."""
    requires = rmap.requires
    have = {d.name for d in rmap.documents}
    out = []
    for r in requires:
        if r["document"] not in have and _is(graph, r["fact"], r.get("test", "true")) and r["form"] not in out:
            out.append(r["form"])
    return out


def return_blockers(graph: Graph) -> list[str]:
    """Reasons that come from the return itself, whatever the state of the e-file mapping."""
    out = []
    unanswered: dict[str, None] = {}
    for target in MUST_COMPUTE:
        for p in missing(graph, target):
            unanswered[p] = None
    if unanswered:
        out.append(f"{len(unanswered)} questions are still unanswered.")
    for path, text in STOPPERS:
        if _is(graph, path, "true"):
            out.append(text)
    if _is(graph, "/1095As", "any"):
        out.append("A Form 1095-A is entered and the premium tax credit rules are not yet updated to 2026.")
    if not _is(graph, "/form8879Complete", "true"):
        out.append("Form 8879 is not complete (taxpayer PIN, signature date, ERO PIN, preparer block).")
    if _is(graph, "/form8867Required", "true") and not _is(graph, "/form8867Ready", "true"):
        out.append("Form 8867 is required and is not complete.")
    return out


def blockers(rmap: mapping.ReturnMap, graph: Graph, params: Mapping[str, Any],
             schemas: str | Path | None = None) -> list[str]:
    out = return_blockers(graph)
    needed = forms_needed(rmap, graph)
    if needed:
        out.append("The return needs forms the e-file output cannot write yet: " + ", ".join(needed) + ".")
    pending = mapping.unverified(rmap)
    if pending:
        out.append("These parts of the e-file mapping have not been checked against the IRS schemas: "
                   + ", ".join(pending) + ".")
    built = build.build_return(rmap, graph, params)
    out.extend(f"E-file output: {p}" for p in built.problems)
    manifest = build.build_manifest(rmap, graph, params)
    out.extend(f"Manifest: {p}" for p in manifest.problems)
    try:
        errors = schema.validate_return(rmap, built.xml, schemas)
        out.extend(f"The return does not pass the IRS schema: {e}" for e in errors[:25])
        errors = schema.validate_manifest(rmap, manifest.xml, schemas)
        out.extend(f"The manifest does not pass the IRS schema: {e}" for e in errors[:25])
    except schema.SchemasMissing as e:
        out.append(str(e))
    return out


def prepare_submission(rmap: mapping.ReturnMap, graph: Graph, params: Mapping[str, Any], *, efin: str,
                       sequence: int, sent_on: datetime.date, schemas: str | Path | None = None) -> Submission:
    """The archive for one return, or NotReadyToFile with every reason. This does not send it."""
    sid = package.submission_id(efin, sent_on, sequence)
    params = {**params, "submissionId": sid, "efin": efin}
    reasons = blockers(rmap, graph, params, schemas)
    if reasons:
        raise NotReadyToFile(reasons)
    built = build.build_return(rmap, graph, params)
    manifest = build.build_manifest(rmap, graph, params)
    return Submission(sid, built.xml, manifest.xml, package.archive(manifest.xml, built.xml), built.documents)


def draft(rmap: mapping.ReturnMap, graph: Graph, params: Mapping[str, Any]) -> build.Built:
    """The XML as it stands, for a developer to read. Never for filing."""
    return build.build_return(rmap, graph, params)
