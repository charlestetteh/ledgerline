"""Local web app. Binds to 127.0.0.1 only; one preparer, one browser.

Run:  python -m ledgerline.app --vault ~/Ledgerline/clients.vault

Safety choices:
  - Nothing is written outside the encrypted vault. Returns are kept decrypted in memory only
    while the vault is unlocked, and the vault locks itself after 15 minutes without a request.
  - Requests must carry the session cookie; changes must also carry a token header, so another
    web page open in the same browser cannot change a return. Requests whose Host header is not
    this machine are refused (protects against DNS rebinding).
  - No outside resources are loaded and pages are not cached.
"""
import re
import secrets
import time
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .. import entry, forms
from ..explain import explain
from ..factgraph import Coll, FactDictionary, Graph, Item
from ..needs import missing
from ..newreturn import PRIMARY, SECONDARY, blank_return
from .. import authforms
from ..ohio import apply_school_district
from ..vault import MIN_PASSPHRASE, Vault, VaultError, WrongPassphrase
from . import screens

HERE = Path(__file__).resolve().parent
RULES = HERE.parent.parent / "rules" / "ty2026"
TAX_YEAR = 2026
IDLE_LOCK_SECONDS = 15 * 60
COOKIE = "ledgerline_session"


def humanize(key: str) -> str:
    key = key.rsplit("/", 1)[-1]
    key = re.sub(r"^writable|^writeable", "", key, flags=re.I)
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|_", " ", key).strip()
    return (words[:1].upper() + words[1:]) if words else key


def show(value: Any, kind: str) -> Any:
    """A stored value in the form the screens edit."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return f"{value:,.2f}"
    if isinstance(value, Coll):
        return list(value.ids)
    if isinstance(value, Item):
        return value.id
    if isinstance(value, frozenset):
        return sorted(value)
    if kind == "TIN":
        return f"{value['area']}-{value['group']}-{value['serial']}"
    if kind == "EIN":
        return f"{value['prefix']}-{value['serial']}"
    if kind in ("PIN", "IPPIN"):
        return value.get("pin", "")
    if kind == "PhoneNumber":
        return f"{value.get('areaCode', '')}-{value.get('officeCode', '')}-{value.get('lineNumber', '')}"
    if kind == "EmailAddress":
        return value.get("email", "")
    if kind == "Day":
        return value.isoformat()
    return value


class State:
    def __init__(self, vault_path: Path, scrypt_n: int | None = None):
        self.vault_path = vault_path
        self.scrypt_n = scrypt_n
        self.vault: Vault | None = None
        self.token: str | None = None
        self.last_seen = 0.0
        self.dictionary = FactDictionary.load(RULES)
        self.open_returns: dict[str, tuple[dict, Graph]] = {}

    def lock(self) -> None:
        if self.vault is not None:
            self.vault.close()
        self.vault, self.token, self.open_returns = None, None, {}

    def unlocked(self, request: Request) -> bool:
        if self.vault is None or self.token is None:
            return False
        if time.time() - self.last_seen > IDLE_LOCK_SECONDS:
            self.lock()
            return False
        cookie = request.cookies.get(COOKIE, "")
        return secrets.compare_digest(cookie, self.token)

    def start_session(self, vault: Vault) -> str:
        self.vault, self.token, self.last_seen = vault, secrets.token_urlsafe(32), time.time()
        return self.token

    # -- returns

    def load(self, rid: str) -> tuple[dict, Graph]:
        if rid not in self.open_returns:
            record = self.vault.get(rid, "return")  # KeyError when absent
            self.open_returns[rid] = (record, entry.load(self.dictionary, record["facts"]))
        return self.open_returns[rid]

    def save(self, rid: str) -> None:
        record, graph = self.open_returns[rid]
        record["facts"] = entry.dump(graph)
        record["label"] = self.label(graph) or record.get("label") or "New return"
        record["updated"] = time.time()
        self.vault.put("return", record, rid)

    @staticmethod
    def label(graph: Graph) -> str:
        get = graph._values.get
        first, last = get(f"/filers/#{PRIMARY}/firstName"), get(f"/filers/#{PRIMARY}/lastName")
        return " ".join(x for x in (last and f"{last},", first) if x)


def create_app(vault_path: str | Path, *, scrypt_n: int | None = None) -> Starlette:
    st = State(Path(vault_path).expanduser(), scrypt_n)
    env = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=select_autoescape(["html"]))
    env.filters["humanize"] = humanize
    env.filters["sentence"] = lambda t: t if t[1:2].isupper() or t[1:2] == "-" or t[:1].isdigit() else t[:1].lower() + t[1:]

    def page(name: str, request: Request, **ctx) -> HTMLResponse:
        return HTMLResponse(env.get_template(name).render(token=st.token or "", year=TAX_YEAR, **ctx))

    # ---------------------------------------------------------------- building a screen

    def field(graph: Graph, path: str, needed: set[str], label: str | None = None) -> dict | None:
        fact = st.dictionary.facts.get(entry.abstract(path))
        if fact is None or fact.writable is None:
            return None
        kind = fact.writable_type
        f = {"path": path, "kind": kind, "label": label or field_label(path, fact),
             "hint": hint(fact, label),
             "value": show(graph._values.get(path), kind), "needed": path in needed, "options": []}
        if kind in ("Enum", "MultiEnum"):
            f["options"] = choices(graph, path)
        elif kind == "CollectionItem":
            target = fact.writable.get("collection", "")
            members = graph._values.get(target)
            f["options"] = [(i, item_title(graph, target, i)) for i in (members.ids if isinstance(members, Coll) else ())]
        return f

    def hint(fact, label: str | None) -> str:
        """Help shown under a field while it has the cursor. Direct File's descriptions are often
        notes to its own developers, so only short, plain ones are passed on."""
        text = " ".join((fact.description or "").split())
        if not text or text == fact.name or len(text) > 200 or re.search(r"TODO|OUT OF SCOPE|N\.B\.|/[a-z]\w+|\bTP\b", text):
            return ""
        return text

    def field_label(path: str, fact) -> str:
        abstract = entry.abstract(path)
        for key in (abstract, "/".join(abstract.split("/")[3:]) if abstract.count("/") > 2 else "", path.rsplit("/", 1)[-1]):
            if key and key in screens.LABELS:
                return screens.LABELS[key]
        return re.sub(r"^\(?writable\)?\s+", "", fact.name or "", flags=re.I) or humanize(path)

    def choices(graph: Graph, path: str) -> list[tuple[str, str]]:
        live = entry.enum_options(graph, path)
        if live is None:
            live = entry.declared_options(st.dictionary, path) or []
        return [(o, humanize(o)) for o in live]

    def item_title(graph: Graph, collection: str, item_id: str, spec: screens.Items | None = None) -> str:
        if collection == "/filers":
            name = " ".join(str(graph._values.get(f"/filers/#{item_id}/{k}", "")) for k in ("firstName", "lastName")).strip()
            return ("Primary filer" if item_id == PRIMARY else "Spouse") + (f": {name}" if name else "")
        if spec is None:
            spec = next((i for s in screens.SECTIONS for i in s.items if i.collection == collection), None)
        keys = spec.title if spec else ()
        text = " ".join(str(graph._values.get(f"{collection}/#{item_id}/{k}", "")) for k in keys).strip()
        return text or (spec.label if spec else "Item")

    def needed_paths(graph: Graph) -> list[str]:
        out: dict[str, None] = {}
        for target in screens.TARGETS:
            for p in missing(graph, target, first_only=True):
                out[p] = None
        return list(out)

    def summary(graph: Graph, needed: list[str]) -> dict:
        rows = []
        for path, label in screens.SUMMARY:
            r = graph.result(path)
            rows.append((label, f"{r.value:,.0f}" if r.complete and r.has_value else None, path))
        problems = []
        for path, text in screens.PROBLEMS:
            r = graph.result(path)
            if r.has_value and r.value is True:
                problems.append(text)
        r = graph.result("/form8867Required")
        if r.has_value and r.value is True:
            done = graph.result("/form8867Ready")
            if not (done.has_value and done.value is True):
                problems.append("Form 8867 is required for this return and is not complete.")
        members = graph._values.get("/1095As")
        if isinstance(members, Coll) and members.ids:
            problems.append("A Form 1095-A is entered. The premium tax credit follows the IRS draft 2026 Form 8962 "
                            "instructions; check the result against the final form before filing.")
        return {"rows": rows, "problems": problems, "needed": len(needed), "headline": headline(graph)}

    def headline(graph: Graph) -> list[dict]:
        """The bottom line first: what comes back or is owed, per return."""
        out = []
        for name, refund, owed in (("Federal", "/overpayment", "/balanceDue"),
                                   ("Ohio", "/ohioOverpayment", "/ohioTaxDue")):
            r, o = graph.result(refund), graph.result(owed)
            if not (r.complete and r.has_value and o.complete and o.has_value):
                out.append({"name": name, "state": "pending", "amount": None, "fact": refund})
            elif o.value > 0:
                out.append({"name": name, "state": "owed", "amount": f"{o.value:,.0f}", "fact": owed})
            else:
                out.append({"name": name, "state": "refund", "amount": f"{r.value:,.0f}", "fact": refund})
        return out

    def navigation(graph: Graph, needed: list[str]) -> list[dict]:
        """The sections in groups, each with how many items it holds and how many answers it waits on."""
        groups = []
        for title, keys in screens.NAV:
            rows = []
            for key in keys:
                section = screens.BY_KEY[key]
                collections = [i.collection for i in section.items if not i.fixed]
                entered = sum(len(v.ids) for v in (graph._values.get(c) for c in collections) if isinstance(v, Coll))
                waiting = 0
                for p in needed:
                    fact = st.dictionary.facts.get(entry.abstract(p))
                    if p in section.top or any(p.startswith(i.collection + "/#") for i in section.items) \
                            or (fact is not None and "/#" not in p and fact.module in section.modules):
                        waiting += 1
                rows.append({"key": key, "title": section.title, "entered": entered, "waiting": waiting})
            groups.append({"title": title, "rows": rows})
        return groups

    def section_view(graph: Graph, section: screens.Section, needed: set[str]) -> dict:
        top = [f for f in (field(graph, p, needed) for p in section.top) if f]
        shown = set(section.top) | {i.collection for i in section.items}
        more = []
        for path, fact in st.dictionary.facts.items():
            if (fact.module in section.modules and fact.writable is not None and "*" not in path
                    and path not in shown and fact.writable_type != "Collection" and not screens.hidden(path)):
                more.append(field(graph, path, needed))
        groups = []
        for spec in section.items:
            members = graph._values.get(spec.collection)
            ids = list(members.ids) if isinstance(members, Coll) else []
            if spec.collection == "/filers" and graph._values.get("/maritalStatus") not in screens.SPOUSE_STATUSES \
                    and not any(k.startswith(f"/filers/#{SECONDARY}/") and not k.endswith("/isPrimaryFiler")
                                for k in graph._values):
                ids = [i for i in ids if i != SECONDARY]
            prefix = spec.collection + "/*/"
            rest = [p[len(prefix):] for p, fact in st.dictionary.facts.items()
                    if p.startswith(prefix) and fact.writable is not None and p[len(prefix):] not in spec.first
                    and not screens.hidden(p)]
            items = []
            for i in ids:
                base = f"{spec.collection}/#{i}/"
                items.append({"id": i, "title": item_title(graph, spec.collection, i, spec),
                              "first": [f for f in (field(graph, base + k, needed) for k in spec.first) if f],
                              "more": [f for f in (field(graph, base + k, needed) for k in rest) if f]})
            groups.append({"spec": spec, "members": items})
        return {"top": top, "more": [m for m in more if m], "groups": groups}

    # ---------------------------------------------------------------- pages

    async def home(request: Request) -> Response:
        returns = sorted(st.vault.all("return").items(), key=lambda kv: -kv[1].get("updated", 0))
        rows = [{"id": rid, "label": r.get("label") or "New return", "year": r.get("year"),
                 "updated": time.strftime("%b %d, %Y %I:%M %p", time.localtime(r.get("updated", 0)))} for rid, r in returns]
        return page("home.html", request, returns=rows)

    async def unlock_page(request: Request) -> Response:
        if st.unlocked(request):
            return RedirectResponse("/", 303)
        return page("unlock.html", request, exists=st.vault_path.exists(), path=str(st.vault_path),
                    min_length=MIN_PASSPHRASE)

    async def return_page(request: Request) -> Response:
        rid, key = request.path_params["rid"], request.path_params.get("section", "taxpayers")
        try:
            record, graph = st.load(rid)
        except KeyError:
            return RedirectResponse("/", 303)
        needed = needed_paths(graph)
        ctx = dict(rid=rid, label=record.get("label") or "New return", sections=screens.SECTIONS, current=key,
                   summary=summary(graph, needed), nav=navigation(graph, needed))
        if key == "explain":
            try:
                found = explain(graph, request.query_params.get("fact", ""))
            except Exception:
                return RedirectResponse(f"/r/{rid}/forms", 303)
            return page("return.html", request, explanation=found, form_view=None, needed_fields=None, view=None,
                        section=None, **ctx)
        if key == "forms":
            return page("return.html", request, form_view=forms.render(graph), needed_fields=None, view=None,
                        section=None, explanation=None, printed=time.strftime("%B %d, %Y"), **ctx)
        if key == "authorizations":
            return page("return.html", request, authorization=authorization_view(graph), needed_fields=None, view=None,
                        section=None, form_view=None, explanation=None, **ctx)
        if key == "needed":
            fields = [f for f in (field(graph, p, set(needed), _needed_label(graph, p)) for p in needed) if f]
            return page("return.html", request, needed_fields=fields, view=None, section=None, form_view=None, explanation=None, **ctx)
        if key not in screens.BY_KEY:
            return RedirectResponse(f"/r/{rid}/taxpayers", 303)
        section = screens.BY_KEY[key]
        return page("return.html", request, section=section, view=section_view(graph, section, set(needed)),
                    needed_fields=None, form_view=None, explanation=None, **ctx)

    # ---------------------------------------------------------------- Forms 2848 and 8821

    def representative() -> dict | None:
        try:
            return st.vault.get("representative", "representative")
        except KeyError:
            return None

    def _matters(params) -> list[authforms.Matter]:
        return [authforms.Matter(params.get(f"d{n}", "").strip(), params.get(f"f{n}", "").strip(),
                                 params.get(f"p{n}", "").strip()) for n in range(1, authforms.MATTER_ROWS + 1)]

    def authorization_view(graph: Graph) -> dict:
        people = [(PRIMARY, item_title(graph, "/filers", PRIMARY))]
        if any(k.startswith(f"/filers/#{SECONDARY}/") and not k.endswith("/isPrimaryFiler") for k in graph._values):
            people.append((SECONDARY, item_title(graph, "/filers", SECONDARY)))
        default = [authforms.Matter("Income", "1040", str(TAX_YEAR))]
        ready = {form: authforms.problems(form, authforms.taxpayer(graph, PRIMARY), representative(), default)
                 for form in authforms.FORMS}
        return {"people": people, "forms": authforms.FORMS, "rows": range(1, authforms.MATTER_ROWS + 1),
                "year": TAX_YEAR, "ready": ready}

    async def authorization_pdf(request: Request) -> Response:
        rid, q = request.path_params["rid"], request.query_params
        try:
            _record, graph = st.load(rid)
        except KeyError:
            return RedirectResponse("/", 303)
        form, who = q.get("form", ""), q.get("who", PRIMARY)
        if who not in (PRIMARY, SECONDARY):
            who = PRIMARY
        try:
            pdf = authforms.produce(form, graph, who, representative(), _matters(q))
        except authforms.NotReady as e:
            return page("problems.html", request, title=f"Form {form} cannot be produced yet", problems=e.problems,
                        back=f"/r/{rid}/authorizations")
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="form-{form}-for-signature.pdf"'})

    async def settings_page(request: Request) -> Response:
        return page("settings.html", request, fields=authforms.REPRESENTATIVE_FIELDS, values=representative() or {})

    async def api_representative(request: Request) -> Response:
        body = await request.json()
        data = {key: str(body.get(key, "") or "").strip()[:200] for key, _label, _req in authforms.REPRESENTATIVE_FIELDS}
        missing_ = [label for key, label, required in authforms.REPRESENTATIVE_FIELDS if required and not data[key]]
        st.vault.put("representative", data, "representative")
        return JSONResponse({"ok": True, "note": ("Saved. Still empty: " + ", ".join(missing_) + ".") if missing_ else "Saved."})

    def _needed_label(graph: Graph, path: str) -> str:
        fact = st.dictionary.facts[entry.abstract(path)]
        label = field_label(path, fact)
        m = re.match(r"(/[^/]+)/#([^/]+)/", path)
        if m:
            spec = next((i for s in screens.SECTIONS for i in s.items if i.collection == m.group(1)), None)
            label = f"{item_title(graph, m.group(1), m.group(2), spec)}: {label}"
        return label

    # ---------------------------------------------------------------- api

    async def api_unlock(request: Request) -> Response:
        body = await request.json()
        passphrase = str(body.get("passphrase", ""))
        try:
            if st.vault_path.exists():
                vault = Vault.open(st.vault_path, passphrase)
            else:
                if passphrase != body.get("confirm"):
                    return JSONResponse({"ok": False, "error": "The two passphrases do not match."})
                st.vault_path.parent.mkdir(parents=True, exist_ok=True)
                extra = {"scrypt_n": st.scrypt_n} if st.scrypt_n else {}
                vault = Vault.create(st.vault_path, passphrase, **extra)
        except WrongPassphrase:
            time.sleep(1)  # slow down guessing
            return JSONResponse({"ok": False, "error": "Wrong passphrase."})
        except VaultError as e:
            return JSONResponse({"ok": False, "error": str(e).capitalize() + "."})
        st.lock()
        token = st.start_session(vault)
        response = JSONResponse({"ok": True})
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict")
        return response

    async def api_lock(request: Request) -> Response:
        st.lock()
        return JSONResponse({"ok": True})

    async def api_new(request: Request) -> Response:
        graph = blank_return(st.dictionary)
        rid = st.vault.put("return", {"label": "New return", "year": TAX_YEAR, "created": time.time(),
                                      "updated": time.time(), "facts": entry.dump(graph)})
        return JSONResponse({"ok": True, "id": rid})

    async def api_delete(request: Request) -> Response:
        rid = request.path_params["rid"]
        st.open_returns.pop(rid, None)
        st.vault.delete(rid)
        return JSONResponse({"ok": True})

    def _after_change(rid: str, graph: Graph, note: str = "", enums: Any = ()) -> Response:
        st.save(rid)
        needed = needed_paths(graph)
        html = env.get_template("summary.html").render(summary=summary(graph, needed), rid=rid)
        options = {}
        for p in list(enums or ())[:400]:   # the choice lists on the open screen may depend on this answer
            try:
                options[str(p)] = choices(graph, str(p))
            except Exception:
                continue
        return JSONResponse({"ok": True, "summary": html, "note": note, "options": options,
                             "label": st.open_returns[rid][0]["label"]})

    async def api_set(request: Request) -> Response:
        rid = request.path_params["rid"]
        try:
            _record, graph = st.load(rid)
        except KeyError:
            return JSONResponse({"ok": False, "error": "This return no longer exists."}, 404)
        body = await request.json()
        path, value, note = str(body.get("path", "")), body.get("value"), ""
        try:
            fact = entry.definition(st.dictionary, path)
            if fact.writable_type == "Collection" or path.endswith("/isPrimaryFiler"):
                raise entry.EntryError("that cannot be changed here")
            if value is None or value == "" or value == []:
                entry.clear(graph, path)
                if path == "/ohioSchoolDistrictNumber":
                    for p in ("/ohioSchoolDistrictHasIncomeTax", "/ohioSchoolDistrictRatePercent",
                              "/ohioSchoolDistrictUsesEarnedIncomeBase"):
                        entry.clear(graph, p)
            elif path == "/ohioSchoolDistrictNumber":
                number = entry.parse(fact, value)
                entry.check(graph, path, number)
                for p in ("/ohioSchoolDistrictRatePercent", "/ohioSchoolDistrictUsesEarnedIncomeBase"):
                    entry.clear(graph, p)
                d = apply_school_district(graph, number)
                note = (f"{d.name}: {d.rate_percent}% on {'earned income' if d.earned_income_base else 'the traditional base'}."
                        if d else "This district has no school district income tax in the 2026 table.")
            else:
                entry.enter(graph, path, value)
        except entry.EntryError as e:
            return JSONResponse({"ok": False, "error": str(e)[:1].upper() + str(e)[1:] + "."})
        return _after_change(rid, graph, note, body.get("enums"))

    async def api_add(request: Request) -> Response:
        rid = request.path_params["rid"]
        _record, graph = st.load(rid)
        collection = str((await request.json()).get("collection", ""))
        spec = next((i for s in screens.SECTIONS for i in s.items if i.collection == collection), None)
        members = graph._values.get(collection)
        if spec is None or spec.fixed:
            return JSONResponse({"ok": False, "error": "Items cannot be added here."})
        ids = list(members.ids) if isinstance(members, Coll) else []  # a return begun before this list existed
        new_id = str(uuid.uuid4())
        graph.set(collection, ids + [new_id])
        st.save(rid)
        return JSONResponse({"ok": True, "id": new_id})

    async def api_remove(request: Request) -> Response:
        rid = request.path_params["rid"]
        _record, graph = st.load(rid)
        body = await request.json()
        collection = str(body.get("collection", ""))
        spec = next((i for s in screens.SECTIONS for i in s.items if i.collection == collection), None)
        if spec is None or spec.fixed:
            return JSONResponse({"ok": False, "error": "Items cannot be removed here."})
        try:
            entry.remove_item(graph, collection, str(body.get("id", "")))
        except entry.EntryError as e:
            return JSONResponse({"ok": False, "error": str(e)})
        return _after_change(rid, graph)

    # ---------------------------------------------------------------- guard

    class Guard(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            host = request.headers.get("host", "").rsplit(":", 1)[0]
            if host not in ("127.0.0.1", "localhost", "testserver"):
                return Response("Forbidden", 403)
            path = request.url.path
            open_paths = path.startswith("/static/") or path in ("/unlock", "/api/unlock")
            if not open_paths:
                if not st.unlocked(request):
                    if path.startswith("/api/"):
                        return JSONResponse({"ok": False, "error": "Locked.", "locked": True}, 401)
                    return RedirectResponse("/unlock", 303)
                if request.method != "GET" and not secrets.compare_digest(
                        request.headers.get("x-ledgerline-token", ""), st.token or ""):
                    return JSONResponse({"ok": False, "error": "Missing token."}, 403)
                st.last_seen = time.time()
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            return response

    app = Starlette(routes=[
        Route("/", home), Route("/unlock", unlock_page),
        Route("/settings", settings_page), Route("/api/representative", api_representative, methods=["POST"]),
        Route("/r/{rid}/authorization.pdf", authorization_pdf),
        Route("/r/{rid}", return_page), Route("/r/{rid}/{section}", return_page),
        Route("/api/unlock", api_unlock, methods=["POST"]), Route("/api/lock", api_lock, methods=["POST"]),
        Route("/api/returns", api_new, methods=["POST"]),
        Route("/api/r/{rid}/set", api_set, methods=["POST"]), Route("/api/r/{rid}/add", api_add, methods=["POST"]),
        Route("/api/r/{rid}/remove", api_remove, methods=["POST"]),
        Route("/api/r/{rid}/delete", api_delete, methods=["POST"]),
        Mount("/static", StaticFiles(directory=HERE / "static")),
    ])
    app.add_middleware(Guard)
    app.state.ledgerline = st
    return app
