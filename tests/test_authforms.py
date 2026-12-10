"""Forms 2848 and 8821. The IRS PDFs are not needed here: a small fillable PDF stands in, so the
tests prove the filling, the checks and the mapping loader, not the real forms' field names."""
import io
from pathlib import Path

import pytest

pypdf = pytest.importorskip("pypdf")
reportlab = pytest.importorskip("reportlab")

from ledgerline import authforms  # noqa: E402
from ledgerline.authforms import Matter, NotReady  # noqa: E402
from test_mef import dictionary, simple  # noqa: E402,F401

REP = {"name": "Pat Preparer", "street": "1 Example Ave", "city": "Pickerington", "state": "OH", "zip": "43147",
       "caf": "0000-00000-R", "ptin": "P01234567", "phone": "614-555-0100", "designation": "h"}
MATTERS = [Matter("Income", "1040", "2023 through 2026")]
FIELDS = ("tpName", "tpTin", "repName", "repCaf", "m1Form", "m1Years")


@pytest.fixture
def stand_in(tmp_path):
    """A blank 'form' with six text fields, and a verified mapping for it."""
    from reportlab.pdfgen import canvas
    blanks, maps = tmp_path / "forms", tmp_path / "maps"
    blanks.mkdir(), maps.mkdir()
    for form in ("2848", "8821"):
        c = canvas.Canvas(str(blanks / f"f{form}.pdf"))
        for n, name in enumerate(FIELDS):
            c.acroForm.textfield(name=name, tooltip=name, x=72, y=700 - 30 * n, width=300, height=20)
        c.showPage()
        c.save()
        (maps / f"f{form}.toml").write_text(
            'revision = "stand-in"\nverified = true\n[fields]\n"taxpayer.name" = "tpName"\n"taxpayer.tin" = "tpTin"\n'
            '"representative.name" = "repName"\n"representative.caf" = "repCaf"\n"matter1.form" = "m1Form"\n'
            '"matter1.periods" = "m1Years"\n')
    return blanks, maps


def read(pdf: bytes) -> dict:
    return {k: v.get("/V") for k, v in pypdf.PdfReader(io.BytesIO(pdf)).get_fields().items()}


def test_values_come_from_the_return_and_the_representative(dictionary):
    g = simple(dictionary)
    client = authforms.taxpayer(g, "primary")
    assert client == {"name": "Testa Sample", "street": "100 Test St", "city": "Pickerington", "state": "OH",
                      "zip": "43147", "tin": "400-01-1234", "phone": ""}
    v = authforms.values("2848", client, REP, MATTERS)
    assert v["taxpayer.cityStateZip"] == "Pickerington, OH 43147"
    assert v["taxpayer.nameAndAddress"] == "Testa Sample\n100 Test St\nPickerington, OH 43147"
    assert v["representative.caf"] == "0000-00000-R" and v["representative.designation"] == "h"
    assert v["matter1.periods"] == "2023 through 2026" and "matter2.form" not in v
    assert "representative.designation" not in authforms.values("8821", client, REP, MATTERS)


def test_the_form_is_filled(dictionary, stand_in):
    blanks, maps = stand_in
    pdf = authforms.produce("8821", simple(dictionary), "primary", REP, MATTERS, blanks=blanks, mappings=maps)
    assert read(pdf) == {"tpName": "Testa Sample", "tpTin": "400-01-1234", "repName": "Pat Preparer",
                         "repCaf": "0000-00000-R", "m1Form": "1040", "m1Years": "2023 through 2026"}


def test_everything_missing_is_named_before_anything_is_produced(dictionary, stand_in, tmp_path):
    blanks, maps = stand_in
    g = simple(dictionary)
    with pytest.raises(NotReady) as e:
        authforms.produce("2848", g, "primary", None, [], blanks=tmp_path, mappings=tmp_path)
    text = " ".join(e.value.problems)
    for part in ("blank Form 2848 is missing", "no field mapping yet", "representative details are not entered",
                 "No tax matter"):
        assert part in text
    with pytest.raises(NotReady) as e:   # Form 2848 needs the Part II designation; a matter must be complete
        authforms.produce("2848", g, "primary", {**REP, "designation": ""}, [Matter("Income", "1040", "")],
                          blanks=blanks, mappings=maps)
    assert any("designation" in p for p in e.value.problems) and any("years or periods" in p for p in e.value.problems)
    with pytest.raises(NotReady):        # a spouse who was never entered
        authforms.produce("8821", g, "spouse", REP, MATTERS, blanks=blanks, mappings=maps)


def test_an_unverified_or_wrong_mapping_is_refused(dictionary, stand_in):
    blanks, maps = stand_in
    g = simple(dictionary)
    good = (maps / "f8821.toml").read_text()
    (maps / "f8821.toml").write_text(good.replace("verified = true", "verified = false"))
    with pytest.raises(NotReady, match="has not been checked"):
        authforms.produce("8821", g, "primary", REP, MATTERS, blanks=blanks, mappings=maps)
    (maps / "f8821.toml").write_text(good.replace('"tpName"', '"noSuchField"'))
    with pytest.raises(NotReady, match="no field named noSuchField"):
        authforms.produce("8821", g, "primary", REP, MATTERS, blanks=blanks, mappings=maps)


def test_listing_fields(stand_in):
    blanks, _ = stand_in
    listed = authforms.fields_of(blanks / "f2848.pdf")
    assert [f["name"] for f in listed] == list(FIELDS) and listed[0]["kind"] == "/Tx" and listed[0]["page"] == 1


def test_the_repository_ships_no_unverified_mapping_as_verified():
    for form in authforms.FORMS:
        fmap = authforms.load_map(form)
        if fmap is not None and fmap.verified:
            assert (authforms.BLANKS / f"f{form}.pdf").exists() and fmap.revision
