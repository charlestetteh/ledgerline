"""The local web app, driven through its ASGI interface (no network, no browser)."""
from decimal import Decimal
import asyncio
import json
import re

import pytest

pytest.importorskip("starlette")
pytest.importorskip("jinja2")

from ledgerline.app.server import COOKIE, create_app  # noqa: E402

PASSPHRASE = "a long test passphrase"


class Client:
    """Just enough of an HTTP client to call an ASGI app in-process."""

    def __init__(self, app, host="127.0.0.1:8765"):
        self.app, self.host, self.cookie, self.token = app, host, None, ""

    def request(self, method, path, body=None, token=True, cookie=True, query=""):
        headers = [(b"host", self.host.encode())]
        if cookie and self.cookie:
            headers.append((b"cookie", f"{COOKIE}={self.cookie}".encode()))
        if token and self.token:
            headers.append((b"x-ledgerline-token", self.token.encode()))
        payload = json.dumps(body).encode() if body is not None else b""
        if body is not None:
            headers.append((b"content-type", b"application/json"))
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
                 "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": query.encode(), "root_path": "",
                 "headers": headers, "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8765)}
        out = {"status": None, "headers": {}, "body": b""}

        async def receive():
            return {"type": "http.request", "body": payload, "more_body": False}

        async def send(message):
            if message["type"] == "http.response.start":
                out["status"] = message["status"]
                for k, v in message["headers"]:
                    out["headers"].setdefault(k.decode().lower(), v.decode())
            elif message["type"] == "http.response.body":
                out["body"] += message.get("body", b"")

        asyncio.run(self.app(scope, receive, send))
        out["text"] = out["body"].decode("utf-8", "replace")
        if out["headers"].get("content-type", "").startswith("application/json"):
            out["json"] = json.loads(out["text"])
        return out

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.request("POST", path, body if body is not None else {}, **kw)

    def unlock(self, passphrase=PASSPHRASE, confirm=None):
        r = self.post("/api/unlock", {"passphrase": passphrase, "confirm": confirm or passphrase})
        if r["json"]["ok"]:
            self.cookie = r["headers"]["set-cookie"].split(";")[0].split("=", 1)[1]
            self.token = self.app.state.ledgerline.token
        return r


@pytest.fixture
def client(tmp_path):
    return Client(create_app(tmp_path / "clients.vault", scrypt_n=2 ** 10))


def new_return(client):
    return client.post("/api/returns")["json"]["id"]


def put(client, rid, path, value, **kw):
    return client.post(f"/api/r/{rid}/set", {"path": path, "value": value, **kw})["json"]


def simple_return(client):
    rid = new_return(client)
    for path, value in [
        ("/maritalStatus", "single"), ("/filingStatus", "single"),
        ("/filers/#primary/firstName", "Testa"), ("/filers/#primary/lastName", "Sample"),
        ("/filers/#primary/tin", "400-01-1234"), ("/filers/#primary/dateOfBirth", "1985-05-05"),
        ("/filers/#primary/isUsCitizenFullYear", True), ("/filers/#primary/canBeClaimed", False),
        ("/filers/#primary/isBlind", False), ("/filers/#primary/isDisabled", False),
        ("/filers/#primary/isStudent", False),
        ("/address", {"streetAddress": "100 Test St", "city": "Pickerington", "stateOrProvence": "OH",
                      "postalCode": "43147"}),
    ]:
        assert put(client, rid, path, value)["ok"], path
    assert client.post(f"/api/r/{rid}/add", {"collection": "/formW2s"})["json"]["ok"]
    graph = client.app.state.ledgerline.open_returns[rid][1]
    w2 = graph._values["/formW2s"].ids[0]
    for key, value in [("filer", "primary"), ("employerName", "Acme Test Co"), ("ein", "31-1234567"),
                       ("writableWages", "52,000"), ("writableFederalWithholding", "5200"),
                       ("writableOasdiWages", "52000"), ("writableOasdiWithholding", "3224"),
                       ("writableMedicareWages", "52000"), ("writableMedicareWithholding", "754")]:
        assert put(client, rid, f"/formW2s/#{w2}/{key}", value)["ok"], key
    return rid


# ---------------------------------------------------------------- access

def test_everything_is_closed_until_unlocked(client):
    assert client.get("/")["status"] == 303 and client.get("/")["headers"]["location"] == "/unlock"
    assert client.post("/api/returns")["status"] == 401
    assert client.get("/unlock")["status"] == 200
    assert "Create the client file" in client.get("/unlock")["text"]


def test_creating_the_vault_checks_the_passphrase(client):
    assert client.unlock("short", "short")["json"]["ok"] is False
    assert "match" in client.unlock(PASSPHRASE, PASSPHRASE + "x")["json"]["error"]
    assert client.unlock()["json"]["ok"] is True
    assert client.get("/")["status"] == 200


def test_wrong_passphrase_and_relock(client, monkeypatch):
    monkeypatch.setattr("ledgerline.app.server.time.sleep", lambda s: None)
    client.unlock()
    rid = new_return(client)
    assert client.post("/api/lock")["json"]["ok"]
    assert client.get(f"/r/{rid}")["status"] == 303
    assert client.unlock("the wrong passphrase")["json"] == {"ok": False, "error": "Wrong passphrase."}
    old_cookie = client.cookie
    assert client.unlock()["json"]["ok"]
    assert client.cookie != old_cookie            # a new session every time
    assert client.get(f"/r/{rid}/taxpayers")["status"] == 200


def test_changes_need_the_token_and_the_cookie(client):
    client.unlock()
    assert client.post("/api/returns", token=False)["status"] == 403
    assert client.post("/api/returns", cookie=False)["status"] == 401


def test_other_host_names_are_refused(client):
    client.unlock()
    client.host = "evil.example:8765"
    assert client.get("/")["status"] == 403
    assert client.get("/static/app.js")["status"] == 403


def test_idle_sessions_lock(client, monkeypatch):
    client.unlock()
    state = client.app.state.ledgerline
    state.last_seen -= 16 * 60
    assert client.get("/")["status"] == 303
    assert state.vault is None and state.open_returns == {}


def test_pages_carry_no_cache_and_content_policy(client):
    client.unlock()
    h = client.get("/")["headers"]
    assert h["cache-control"] == "no-store"
    assert "default-src 'self'" in h["content-security-policy"]


# ---------------------------------------------------------------- returns

def test_every_screen_renders_for_a_blank_return(client):
    from ledgerline.app import screens
    client.unlock()
    rid = new_return(client)
    for section in [s.key for s in screens.SECTIONS] + ["needed"]:
        r = client.get(f"/r/{rid}/{section}")
        assert r["status"] == 200, section
    assert client.get(f"/r/{rid}/nonsense")["status"] == 303
    assert client.get("/r/not-a-return/taxpayers")["status"] == 303


def test_a_simple_return_computes_and_survives_a_relock(client):
    client.unlock()
    rid = simple_return(client)
    assert put(client, rid, "/ohioSchoolDistrictNumber", "2307")["note"].startswith("Pickerington LSD: 1%")
    assert put(client, rid, "/ohioTaxWithheld", "1300")["ok"]
    graph = client.app.state.ledgerline.open_returns[rid][1]
    # The remaining questions are all yes/no or a choice; answering them finishes the return.
    for _ in range(4):
        page = client.get(f"/r/{rid}/needed")["text"]
        if "Nothing is outstanding" in page:
            break
        for path, kind in re.findall(r'data-path="([^"]+)" data-kind="([^"]+)"', page):
            value = False if kind == "Boolean" else "neither" if path == "/wasK12Educators" else None
            if value is not None:
                put(client, rid, path, value)
    assert "Nothing is outstanding" in client.get(f"/r/{rid}/needed")["text"]
    assert graph.result("/agi").value == 52000
    assert graph.result("/taxableIncome").value == 35900       # 52,000 less the 16,100 standard deduction
    assert graph.result("/totalTax").value == 4063              # tax table, $35,900 to $35,950 row
    assert graph.result("/overpayment").value == 1137
    assert graph.result("/ohioTotalTax").value == 987           # 332 + 2.75% of (52,000 - 2,150 - 26,050)
    assert graph.result("/sd100Tax").value == 499               # 1% of 49,850

    client.post("/api/lock")
    client.unlock()
    home = client.get("/")["text"]
    assert "Sample, Testa" in home
    page = client.get(f"/r/{rid}/w2")["text"]
    assert 'value="52,000.00"' in page and "Acme Test Co" in page
    assert "$1,137" in page


def test_bad_entries_are_refused_with_a_reason_and_not_stored(client):
    client.unlock()
    rid = new_return(client)
    r = put(client, rid, "/filers/#primary/tin", "123")
    assert r["ok"] is False and "9 digits" in r["error"]
    assert put(client, rid, "/filers/#primary/isPrimaryFiler", False)["ok"] is False
    assert put(client, rid, "/agi", "5")["ok"] is False                 # a computed figure
    assert put(client, rid, "/maritalStatus", "complicated")["ok"] is False
    graph = client.app.state.ledgerline.open_returns[rid][1]
    assert "/filers/#primary/tin" not in graph._values


def test_choice_lists_follow_the_answers(client):
    client.unlock()
    rid = new_return(client)
    r = put(client, rid, "/maritalStatus", "single", enums=["/filingStatus"])
    offered = [value for value, _ in r["options"]["/filingStatus"]]
    assert "single" in offered and "marriedFilingJointly" not in offered
    # Before anything is known, the screen offers every filing status instead of an empty list.
    rid2 = new_return(client)
    page = client.get(f"/r/{rid2}/taxpayers")["text"]
    assert 'value="marriedFilingJointly"' in page and 'value="single"' in page


def test_clearing_an_answer(client):
    client.unlock()
    rid = new_return(client)
    put(client, rid, "/filers/#primary/firstName", "Testa")
    assert put(client, rid, "/filers/#primary/firstName", None)["ok"]
    graph = client.app.state.ledgerline.open_returns[rid][1]
    assert "/filers/#primary/firstName" not in graph._values


def test_items_can_be_added_and_removed_but_not_filers(client):
    client.unlock()
    rid = new_return(client)
    assert client.post(f"/api/r/{rid}/add", {"collection": "/filers"})["json"]["ok"] is False
    assert client.post(f"/api/r/{rid}/add", {"collection": "/formW2s"})["json"]["ok"]
    graph = client.app.state.ledgerline.open_returns[rid][1]
    w2 = graph._values["/formW2s"].ids[0]
    put(client, rid, f"/formW2s/#{w2}/employerName", "Acme Test Co")
    assert client.post(f"/api/r/{rid}/remove", {"collection": "/formW2s", "id": w2})["json"]["ok"]
    assert list(graph._values["/formW2s"].ids) == []
    assert not any(k.startswith(f"/formW2s/#{w2}/") for k in graph._values)


def test_deleting_a_return(client):
    client.unlock()
    rid = new_return(client)
    assert client.post(f"/api/r/{rid}/delete")["json"]["ok"]
    assert client.get(f"/r/{rid}")["status"] == 303
    assert "No returns yet" in client.get("/")["text"]


def test_nothing_readable_is_written_to_disk(client, tmp_path):
    client.unlock()
    simple_return(client)
    client.post("/api/lock")
    for f in tmp_path.rglob("*"):
        if f.is_file():
            data = f.read_bytes()
            assert b"Sample" not in data and b"400011234" not in data and b"Acme" not in data, f


def test_forms_view_lists_the_lines_of_a_worked_return(client):
    client.unlock()
    rid = simple_return(client)
    put(client, rid, "/ohioSchoolDistrictNumber", "2307")
    page = client.get(f"/r/{rid}/forms")
    assert page["status"] == 200
    text = page["text"]
    for expected in ("Form 1040", "Form W-2: Acme Test Co", "Ohio IT 1040", "Ohio SD 100", "Form 8879",
                     "not a substitute", "52,000"):
        assert expected in text, expected
    assert "Schedule C" not in text and "Form 8863" not in text


def test_explain_shows_where_a_figure_comes_from(client):
    client.unlock()
    rid = simple_return(client)
    assert client.get(f"/r/{rid}/explain")["status"] == 303            # no fact named: back to the forms
    page = client.get(f"/r/{rid}/explain", query="fact=/formW2Withholding")
    assert page["status"] == 200
    assert "What it was worked out from" in page["text"] and "5,200" in page["text"]
    assert client.get(f"/r/{rid}/explain", query="fact=/noSuchFact")["status"] == 303


def test_spouse_block_appears_only_when_it_applies(client):
    client.unlock()
    rid = new_return(client)
    assert "/filers/#spouse/firstName" not in client.get(f"/r/{rid}/taxpayers")["text"]
    put(client, rid, "/maritalStatus", "married")
    page = client.get(f"/r/{rid}/taxpayers")["text"]
    assert "/filers/#spouse/firstName" in page
    put(client, rid, "/filers/#spouse/firstName", "Pat")
    put(client, rid, "/maritalStatus", "single")              # entries are never hidden once made
    assert "/filers/#spouse/firstName" in client.get(f"/r/{rid}/taxpayers")["text"]


def test_fields_carry_plain_labels(client):
    client.unlock()
    rid = new_return(client)
    client.post(f"/api/r/{rid}/add", {"collection": "/formW2s"})
    page = client.get(f"/r/{rid}/w2")["text"]
    for label in ("Wages (box 1)", "Federal income tax withheld (box 2)", "Employer identification number (box b)"):
        assert label in page
    assert "SSN or ITIN" in client.get(f"/r/{rid}/taxpayers")["text"]


def test_1099_forms_are_entered_one_by_one_and_assigned_to_a_business(client):
    client.unlock()
    rid = simple_return(client)
    graph = client.app.state.ledgerline.open_returns[rid][1]

    def add(collection):
        assert client.post(f"/api/r/{rid}/add", {"collection": collection})["json"]["ok"]
        return graph._values[collection].ids[-1]

    b = add("/businesses")
    for key, value in (("filer", "primary"), ("name", "Test Lawn Care"), ("materiallyParticipated", True)):
        assert put(client, rid, f"/businesses/#{b}/{key}", value)["ok"], key
    n = add("/form1099Necs")
    page = client.get(f"/r/{rid}/business")["text"]
    assert "Business this 1099-NEC belongs to" in page and "Test Lawn Care" in page
    assert f"/form1099Necs/#{n}/business" in client.get(f"/r/{rid}/needed")["text"]
    for key, value in (("business", b), ("payer", "Client One"), ("writableAmount", "7,000"),
                       ("writableFederalWithholding", "300")):
        assert put(client, rid, f"/form1099Necs/#{n}/{key}", value)["ok"], key
    assert graph.get(f"/businesses/#{b}/netProfit") == 7000
    assert graph.get("/totalWithholding") == 5500

    d = add("/form1099Divs")
    for key, value in (("filer", "primary"), ("payer", "Test Fund"), ("writableOrdinaryDividends", "2000"),
                       ("writableQualifiedDividends", "1500")):
        assert put(client, rid, f"/form1099Divs/#{d}/{key}", value)["ok"], key
    s = add("/capitalSales")
    for key, value in (("filer", "primary"), ("description", "10 sh Test Corp"), ("term", "longTerm"),
                       ("writableProceeds", "900"), ("writableCostBasis", "1000.50"), ("writableAdjustment", "-25")):
        assert put(client, rid, f"/capitalSales/#{s}/{key}", value)["ok"], key
    assert graph.get(f"/capitalSales/#{s}/gainOrLoss") == Decimal("-125.50")
    assert "Total ordinary dividends (box 1a)" in client.get(f"/r/{rid}/investments")["text"]
    forms = client.get(f"/r/{rid}/forms")["text"]
    for title in ("Form 8949", "Schedule D", "Qualified Dividends and Capital Gain Tax Worksheet"):
        assert title in forms

    # Removing the business must not leave the 1099-NEC silently counted nowhere.
    assert client.post(f"/api/r/{rid}/remove", {"collection": "/businesses", "id": b})["json"]["ok"]
    assert f"/form1099Necs/#{n}/business" not in graph._values


def test_menu_is_grouped_and_the_bottom_line_comes_first(client):
    client.unlock()
    rid = simple_return(client)
    page = client.get(f"/r/{rid}/w2")["text"]
    for group in ("Review", "Client", "Income", "Deductions and credits", "State", "Finish"):
        assert f'<span class="grouptitle">{group}</span>' in page
    assert "Federal result" in page and "Needs answers" in page      # said in words, not by colour alone
    assert page.index('class="headline"') < page.index("<h2>Results</h2>")
    assert 'data-action="density"' in page


def test_entries_for_an_item_that_is_gone_are_refused(client):
    client.unlock()
    rid = new_return(client)
    answer = put(client, rid, "/formW2s/#not-there/employerName", "Acme Test Co")
    assert answer["ok"] is False and "no longer exists" in answer["error"]
    added = client.post(f"/api/r/{rid}/add", {"collection": "/formW2s"})["json"]
    assert put(client, rid, f"/formW2s/#{added['id']}/employerName", "Acme Test Co")["ok"]


def test_representative_details_and_the_authorization_screen(client):
    client.unlock()
    rid = simple_return(client)
    assert "Your representative details" in client.get("/settings")["text"]
    page = client.get(f"/r/{rid}/authorizations")["text"]
    assert "Forms 2848 and 8821" in page and "representative details are not entered" in page
    saved = client.post("/api/representative", {"name": "Pat Preparer", "caf": "0000-00000-R", "bogus": "x"})["json"]
    assert saved["ok"] and "Still empty" in saved["note"] and "PTIN" in saved["note"]
    settings = client.get("/settings")["text"]
    assert 'value="0000-00000-R"' in settings and "bogus" not in settings
    assert b"0000-00000-R" not in client.app.state.ledgerline.vault_path.read_bytes()   # encrypted at rest
    answer = client.get(f"/r/{rid}/authorization.pdf", query="form=8821&who=primary&d1=Income&f1=1040&p1=2026")
    assert "cannot be produced yet" in answer["text"]       # says why instead of making a partial form
