"""Entry checks, the missing-answers tracer, and the encrypted vault. All data is invented."""
import datetime
import sqlite3
from decimal import Decimal as D

import pytest

from ledgerline import entry
from ledgerline.needs import missing
from ledgerline.vault import Vault, VaultError, WrongPassphrase
from test_ty2026 import DICTIONARY, load, primary, wages_key

FAST = dict(scrypt_n=2 ** 10)  # tests only; real vaults use the default work factor
PASS = "correct horse battery"


# ---- entry

def test_parse_and_check_amounts_dates_and_identifiers():
    g = load("single-50k-no-credits")
    assert entry.enter(g, wages_key(g), "61,250.50") == D("61250.50")
    with pytest.raises(entry.EntryError):
        entry.enter(g, "/primaryFilerQualifiedTipsWritable", "-5")           # Min 0
    with pytest.raises(entry.EntryError):
        entry.enter(g, primary(g) + "/dateOfBirth", "2026-06-01")            # after the limit
    assert entry.enter(g, primary(g) + "/dateOfBirth", "1990-02-03") == datetime.date(1990, 2, 3)
    assert entry.enter(g, primary(g) + "/tin", "123-00-4567") == {"area": "123", "group": "00", "serial": "4567"}
    with pytest.raises(entry.EntryError):
        entry.enter(g, primary(g) + "/tin", "000-00-4567")
    with pytest.raises(entry.EntryError):
        entry.enter(g, "/paidPreparerPtin", "12345678")                      # must look like P01234567
    assert entry.enter(g, "/paidPreparerPtin", "P01234567") == "P01234567"
    with pytest.raises(entry.EntryError):
        entry.enter(g, "/eroPin", "00000")
    with pytest.raises(entry.EntryError):
        entry.enter(g, "/form8867Line1", "maybe")                            # not one of the choices
    assert entry.enter(g, "/form8867Line1", "yes") == "yes"
    with pytest.raises(entry.EntryError):
        entry.enter(g, "/totalTax", 5)                                       # computed


def test_collections_and_items():
    g = load("single-50k-no-credits")
    entry.enter(g, "/carLoans", ["a", "b"])
    entry.enter(g, "/carLoans/#a/vin", "1HGCM82633A004352")
    with pytest.raises(entry.EntryError):
        entry.enter(g, "/carLoans/#b/vin", "TOO-SHORT")
    entry.enter(g, "/carLoans/#a/interestPaid", 900)
    entry.remove_item(g, "/carLoans", "a")
    assert "/carLoans/#a/vin" not in g._values and g.get("/carLoanInterestTotal") == 0
    entry.enter(g, "/businesses", ["x"])
    with pytest.raises(entry.EntryError):
        entry.enter(g, "/businesses/#x/filer", "nobody")                     # not a filer
    entry.enter(g, "/businesses/#x/filer", primary(g).rsplit("#", 1)[1])


def test_bank_account_check_digit():
    fact = DICTIONARY.facts["/bankAccount"]
    ok = {"accountType": "Checking", "routingNumber": "021000021", "accountNumber": "12345678"}
    assert entry.parse(fact, ok)["routingNumber"] == "021000021"
    with pytest.raises(entry.EntryError):
        entry.parse(fact, dict(ok, routingNumber="021000022"))


def test_dump_and_load_round_trip_gives_the_same_return():
    g = load("hsa-mfj-one-8889-v2")
    data = entry.dump(g)
    import json
    h = entry.load(DICTIONARY, json.loads(json.dumps(data)))
    assert entry.dump(h) == data
    for path in ("/agi", "/taxableIncome", "/totalTax", "/ohioTotalTax"):
        assert h.get(path) == g.get(path)


# ---- missing answers

def test_nothing_is_missing_on_a_finished_return():
    g = load("single-50k-no-credits")
    assert missing(g, "/totalTax") == []


def test_missing_names_the_blocking_entry_and_only_that():
    g = load("single-50k-no-credits")
    entry.clear(g, "/studentLoanInterestAmount")
    assert missing(g, "/totalTax") == ["/studentLoanInterestAmount"]
    wages = wages_key(g)
    entry.clear(g, wages)                                        # wages are optional on a W-2 (treated as zero)
    assert wages not in missing(g, "/totalTax")
    entry.clear(g, "/filingStatus")
    assert "/filingStatus" in missing(g, "/totalTax")


def test_missing_reaches_into_collection_items():
    g = load("single-50k-no-credits")
    entry.enter(g, "/businesses", ["x"])
    need = missing(g, "/totalTax")
    assert "/businesses/#x/filer" in need
    entry.enter(g, "/businesses/#x/filer", primary(g).rsplit("#", 1)[1])
    assert missing(g, "/totalTax") == []
    assert missing(g, "/selfEmploymentOutOfScope") == ["/businesses/#x/materiallyParticipated"]


# ---- vault

def test_vault_round_trip_and_wrong_passphrase(tmp_path):
    path = tmp_path / "clients.vault"
    v = Vault.create(path, PASS, **FAST)
    rid = v.put("return", {"name": "Invented Person", "facts": {"/filingStatus": "single"}})
    v.close()
    with pytest.raises(WrongPassphrase):
        Vault.open(path, "not the passphrase")
    v = Vault.open(path, PASS)
    assert v.get(rid, "return")["facts"] == {"/filingStatus": "single"}
    assert list(v.all("return")) == [rid] and v.all("client") == {}
    v.put("return", {"name": "Changed"}, rid)
    assert v.get(rid)["name"] == "Changed"
    v.delete(rid)
    assert v.all("return") == {}
    assert oct(path.stat().st_mode & 0o777) == "0o600"


def test_nothing_readable_is_left_in_the_file(tmp_path):
    path = tmp_path / "clients.vault"
    v = Vault.create(path, PASS, **FAST)
    v.put("return", {"name": "Zebediah Quillfeather", "ssn": "123-00-4567"})
    v.close()
    raw = path.read_bytes()
    for needle in (b"Zebediah", b"Quillfeather", b"123-00-4567", b"return", PASS.encode()):
        assert needle not in raw


def test_tampering_is_detected(tmp_path):
    path = tmp_path / "clients.vault"
    v = Vault.create(path, PASS, **FAST)
    a, b = v.put("return", {"n": 1}), v.put("return", {"n": 2})
    v.close()
    db = sqlite3.connect(path)
    (nonce, body), = db.execute("SELECT nonce, body FROM records WHERE id = ?", (a,))
    db.execute("UPDATE records SET nonce = ?, body = ? WHERE id = ?", (nonce, body, b))  # swap one row into another
    db.commit()
    db.close()
    v = Vault.open(path, PASS)
    assert v.get(a) == {"n": 1}
    with pytest.raises(VaultError):
        v.get(b)


def test_change_passphrase_and_rules(tmp_path):
    path = tmp_path / "clients.vault"
    with pytest.raises(VaultError):
        Vault.create(path, "short", **FAST)
    path.unlink(missing_ok=True)
    v = Vault.create(path, PASS, **FAST)
    rid = v.put("return", {"n": 1})
    with pytest.raises(WrongPassphrase):
        v.change_passphrase("wrong one entirely", "another long passphrase")
    v.change_passphrase(PASS, "another long passphrase")
    v.close()
    with pytest.raises(WrongPassphrase):
        Vault.open(path, PASS)
    assert Vault.open(path, "another long passphrase").get(rid) == {"n": 1}
    with pytest.raises(VaultError):
        Vault.create(path, PASS, **FAST)                          # never overwrite an existing vault
