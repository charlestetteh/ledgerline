"""E-file output. All data here is invented.

Two mappings are used. The real one (rules/mef) is provisional and is only checked for what can
be checked without the IRS schemas. The stand-in one (tests/fixtures) has an invented schema so
the machinery can be tested end to end; see tests/fixtures/README.md.
"""
import dataclasses
import datetime
import io
import zipfile
from decimal import Decimal as D
from pathlib import Path

import pytest
from lxml import etree

from ledgerline import entry
from ledgerline.factgraph import FactDictionary
from ledgerline.mef import build, checks, mapping, package, schema
from ledgerline.needs import missing
from ledgerline.newreturn import blank_return

HERE = Path(__file__).resolve().parent
STANDIN_MAP = HERE / "fixtures" / "mef"
STANDIN_SCHEMA = HERE / "fixtures" / "mef_schema"
NS = {"e": "http://www.irs.gov/efile"}
PARAMS = dict(returnTimestamp=datetime.datetime(2027, 2, 1, 9, 0, tzinfo=datetime.timezone.utc),
              taxPeriodBegin="2026-01-01", taxPeriodEnd="2026-12-31", softwareId="26000000", softwareVersion="0.1")


@pytest.fixture(scope="module")
def dictionary():
    return FactDictionary.load(HERE.parent / "rules" / "ty2026")


@pytest.fixture(scope="module")
def real():
    return mapping.load()


@pytest.fixture(scope="module")
def standin():
    return mapping.load(root=STANDIN_MAP)


def simple(dictionary):
    """Single filer, one W-2 of $52,000 with $5,200 withheld, everything else answered no."""
    g = blank_return(dictionary)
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
        entry.enter(g, path, value)
    g.set("/formW2s", ["w1"])
    for key, value in [("filer", "primary"), ("employerName", "Acme Test Co"), ("ein", "31-1234567"),
                       ("writableWages", "52000"), ("writableFederalWithholding", "5200"),
                       ("writableOasdiWages", "52000"), ("writableOasdiWithholding", "3224"),
                       ("writableMedicareWages", "52000"), ("writableMedicareWithholding", "754")]:
        entry.enter(g, f"/formW2s/#w1/{key}", value)
    for _ in range(4):
        todo = {p for t in checks.MUST_COMPUTE for p in missing(g, t)}
        if not todo:
            break
        for p in todo:
            if entry.definition(dictionary, p).writable_type == "Boolean":
                entry.enter(g, p, False)
            elif p == "/wasK12Educators":
                entry.enter(g, p, "neither")
    assert not missing(g, "/totalTax")
    return g


def signed(g):
    """Preparer block and Form 8879 filled in."""
    g.set("/eroEfin", "123456")
    g.set("/eroPin", "24680")
    g.set("/paidPreparerName", "Pat Preparer")
    g.set("/paidPreparerPtin", "P01234567")
    g.set("/paidPreparerFirmName", "Example Tax Service")
    g.set("/primaryFilerPinEntry", "eroEnters")
    g.set("/primaryFilerSignaturePin", "13579")
    g.set("/primaryFilerSigned8879On", datetime.date(2027, 2, 1))
    assert g.get("/form8879Complete") is True
    return g


def text(root, path):
    found = root.xpath(path, namespaces=NS)
    return found[0].text if found else None


# ---------------------------------------------------------------- the real (provisional) mapping

def test_real_mapping_names_only_facts_that_exist(real, dictionary):
    assert mapping.check_facts(real, dictionary) == []


def test_real_mapping_is_marked_unverified(real):
    """Until a person has compared it with the IRS package. Flipping these is a deliberate act."""
    assert mapping.unverified(real) == ["return header and manifest", "IRS1040", "IRSW2"]


def test_draft_of_a_simple_return_carries_the_computed_figures(real, dictionary):
    built = checks.draft(real, simple(dictionary), PARAMS)
    root = etree.fromstring(built.xml)
    assert root.get("returnVersion") == real.return_version
    assert built.documents == ["IRS1040", "IRSW2"]
    assert root.find("e:ReturnData", NS).get("documentCnt") == "2"
    f = "/e:Return/e:ReturnData/e:IRS1040/"
    assert text(root, f + "e:IndividualReturnFilingStatusCd") == "1"
    assert text(root, f + "e:WagesAmt") == "52000"
    assert text(root, f + "e:TotalItemizedOrStandardDedAmt") == "16100"
    assert text(root, f + "e:TaxableIncomeAmt") == "35900"
    assert text(root, f + "e:TotalTaxAmt") == "4063"
    assert text(root, f + "e:WithholdingTaxAmt") == "5200"
    assert text(root, f + "e:RefundAmt") == "1137"
    assert text(root, f + "e:OwedAmt") is None                         # zero, so left out
    assert text(root, f + "e:PrimaryBlindInd") is None                 # an unchecked box is left out
    w = "/e:Return/e:ReturnData/e:IRSW2/"
    assert text(root, w + "e:EmployerEIN") == "311234567"
    assert text(root, w + "e:SocialSecurityTaxAmt") == "3224"
    assert text(root, "/e:Return/e:ReturnHeader/e:Filer/e:PrimarySSN") == "400011234"
    assert text(root, "/e:Return/e:ReturnHeader/e:Filer/e:PrimaryNameControlTxt") == "SAMP"
    # The header cannot be finished without the signature and preparer entries, and says so.
    assert any("PrimarySignaturePIN" in str(p) for p in built.problems)
    assert any(p.element == "OriginatorGrp/EFIN" for p in built.problems)


def test_real_mapping_cannot_be_packaged_yet(real, dictionary):
    g = signed(simple(dictionary))
    with pytest.raises(checks.NotReadyToFile) as e:
        checks.prepare_submission(real, g, PARAMS, efin="123456", sequence=1,
                                  sent_on=datetime.date(2027, 2, 1), schemas=HERE / "no-such-folder")
    reasons = "\n".join(e.value.blockers)
    assert "have not been checked against the IRS schemas" in reasons
    assert "No IRS schema package" in reasons


def test_forms_the_output_cannot_write_yet_are_named(real, dictionary):
    g = simple(dictionary)
    assert checks.forms_needed(real, g) == []
    g.set("/businesses", ["b1"])
    for key, value in [("filer", "primary"), ("name", "Test Lawn Care"), ("materiallyParticipated", True),
                       ("otherReceipts", "20000")]:
        entry.enter(g, f"/businesses/#b1/{key}", value)
    needed = checks.forms_needed(real, g)
    for form in ("Schedule 1", "Schedule 2", "Schedule C", "Schedule SE"):
        assert form in needed
    assert len(needed) == len(set(needed))


# ---------------------------------------------------------------- the machinery, on the stand-in

def test_standin_return_is_valid_against_its_schema(standin, dictionary):
    built = build.build_return(standin, simple(dictionary), PARAMS)
    assert built.problems == []
    assert schema.validate_return(standin, built.xml, STANDIN_SCHEMA) == []
    assert schema.crosscheck(standin, STANDIN_SCHEMA) == []


def test_validation_reports_what_is_wrong(standin, dictionary):
    built = build.build_return(standin, simple(dictionary), {**PARAMS, "softwareId": "not eight digits"})
    errors = schema.validate_return(standin, built.xml, STANDIN_SCHEMA)
    assert errors and "SoftwareId" in errors[0].message


def test_one_document_per_item_and_per_claimed_dependent(standin, dictionary):
    g = simple(dictionary)
    g.set("/formW2s", ["w1", "w2"])
    for key, value in [("filer", "primary"), ("employerName", "Second Test Co"), ("ein", "31-7654321"),
                       ("writableWages", "1000.49"), ("writableFederalWithholding", "0"), ("retirementPlan", True)]:
        entry.enter(g, f"/formW2s/#w2/{key}", value)
    built = build.build_return(standin, g, PARAMS)
    root = built.root
    assert built.documents == ["StandIn1040", "StandInW2", "StandInW2"]
    assert root.find("e:ReturnData", NS).get("documentCnt") == "3"
    ids = [el.get("documentId") for el in root.find("e:ReturnData", NS)]
    assert ids == ["StandIn1040-0001", "StandInW2-0001", "StandInW2-0002"]
    assert [el.text for el in root.xpath("//e:StandInW2/e:WagesAmt", namespaces=NS)] == ["52000", "1000"]
    assert len(root.xpath("//e:StandInW2/e:RetirementPlanInd", namespaces=NS)) == 1
    assert root.xpath("//e:DependentDetail", namespaces=NS) == []


def test_crosscheck_finds_wrong_names_order_and_missing_required(standin):
    doc = standin.documents[0]
    items = list(doc.items)
    renamed = dataclasses.replace(items[0], xml="FilingStatusCode")
    wrong = dataclasses.replace(doc, items=tuple([renamed] + items[1:]))
    found = schema.crosscheck(dataclasses.replace(standin, documents=(wrong, standin.documents[1])), STANDIN_SCHEMA)
    kinds = {(f.kind, f.element) for f in found}
    assert ("unknown element", "FilingStatusCode") in kinds
    assert ("required element not mapped", "FilingStatusCd") in kinds

    swapped = dataclasses.replace(doc, items=tuple(items[:-2] + [items[-1], items[-2]]))
    found = schema.crosscheck(dataclasses.replace(standin, documents=(swapped, standin.documents[1])), STANDIN_SCHEMA)
    assert [(f.kind, f.element) for f in found] == [("out of order", "TotalTaxAmt")]

    nested = standin.documents[1]
    inner = dataclasses.replace(nested.items[1], items=(dataclasses.replace(nested.items[1].items[0], xml="Nope"),))
    broken = dataclasses.replace(nested, items=(nested.items[0], inner) + nested.items[2:])
    found = schema.crosscheck(dataclasses.replace(standin, documents=(doc, broken)), STANDIN_SCHEMA)
    assert ("unknown element", "EmployerName/Nope") in {(f.kind, f.element) for f in found}

    unknown = dataclasses.replace(doc, name="NoSuchForm")
    found = schema.crosscheck(dataclasses.replace(standin, documents=(unknown,)), STANDIN_SCHEMA)
    assert [f.kind for f in found] == ["no schema file"]


def test_a_signed_return_packages_end_to_end(standin, dictionary):
    g = signed(simple(dictionary))
    s = checks.prepare_submission(standin, g, PARAMS, efin="123456", sequence=42,
                                  sent_on=datetime.date(2027, 2, 1), schemas=STANDIN_SCHEMA)
    assert s.submission_id == "12345620270320000042"
    with zipfile.ZipFile(io.BytesIO(s.archive)) as z:
        assert z.namelist() == ["manifest/manifest.xml", "xml/submission.xml"]     # and no folder entries
        assert z.read("xml/submission.xml") == s.return_xml
        manifest = etree.fromstring(z.read("manifest/manifest.xml"))
    assert manifest.tag == "{http://www.irs.gov/efile}IRSSubmissionManifest"
    assert text(manifest, "/e:IRSSubmissionManifest/e:SubmissionId") == s.submission_id
    assert text(manifest, "/e:IRSSubmissionManifest/e:TIN") == "400011234"


def test_packaging_is_refused_with_every_reason(standin, dictionary):
    g = simple(dictionary)                       # not signed
    g.set("/businesses", ["b1"])                 # and it needs a form the stand-in cannot write
    with pytest.raises(checks.NotReadyToFile) as e:
        checks.prepare_submission(standin, g, {**PARAMS, "softwareId": "x"}, efin="123456", sequence=1,
                                  sent_on=datetime.date(2027, 2, 1), schemas=STANDIN_SCHEMA)
    reasons = "\n".join(e.value.blockers)
    assert "Form 8879 is not complete" in reasons
    assert "Schedule C" in reasons
    assert "does not pass the IRS schema" in reasons
    assert "questions are still unanswered" in reasons


def test_an_unfinished_return_is_refused(standin, dictionary):
    g = blank_return(dictionary)
    reasons = checks.return_blockers(g)
    assert any("unanswered" in r for r in reasons)


# ---------------------------------------------------------------- formats

def test_amounts_round_half_up_to_whole_dollars():
    f = build.FORMATS["amount"]
    assert f(D("1000.49")) == "1000" and f(D("1000.50")) == "1001" and f(D("-12.50")) == "-13" and f(0) == "0"
    with pytest.raises(Exception):
        f(True)


def test_name_control():
    f = build.FORMATS["name_control"]
    assert f("Sample") == "SAMP"
    assert f("O'Neil") == "ONEI"
    assert f("Li") == "LI"
    assert f("Smith-Jones") == "SMIT"
    assert f("de la Cruz") == "DELA"
    with pytest.raises(Exception):
        f("123")


def test_identifiers_and_dates():
    assert build.FORMATS["ssn"]({"area": "400", "group": "01", "serial": "1234"}) == "400011234"
    assert build.FORMATS["ein"]({"prefix": "31", "serial": "1234567"}) == "311234567"
    assert build.FORMATS["zip"]("43147-1234") == "431471234"
    assert build.FORMATS["date"](datetime.date(2027, 2, 1)) == "2027-02-01"
    assert build.FORMATS["timestamp"](PARAMS["returnTimestamp"]) == "2027-02-01T09:00:00+00:00"
    for kind, bad in (("ssn", "12345"), ("zip", "4314"), ("timestamp", datetime.datetime(2027, 2, 1))):
        with pytest.raises(Exception):
            build.FORMATS[kind](bad)


def test_text_is_cleaned_and_cut(standin, dictionary):
    assert build.FORMATS["text"]("  Acme   Test\tCo™ <b> ") == "Acme Test Co b"
    g = simple(dictionary)
    g.set("/formW2s/#w1/employerName", "A" * 60 + " " + "B" * 60)   # longer than entry would accept
    built = build.build_return(standin, g, PARAMS)
    name = text(built.root, "//e:StandInW2/e:EmployerName/e:BusinessNameLine1Txt")
    assert len(name) <= 75


def test_missing_required_values_and_unknown_codes_are_problems(standin, dictionary):
    g = simple(dictionary)
    built = build.build_return(standin, g, {k: v for k, v in PARAMS.items() if k != "softwareId"})
    assert [str(p) for p in built.problems] == ["ReturnHeader/SoftwareId: is required and has no value (softwareId)"]
    doc = standin.documents[0]
    narrowed = dataclasses.replace(doc.items[0], codes={"marriedFilingJointly": "2"})
    rmap = dataclasses.replace(standin, documents=(dataclasses.replace(doc, items=(narrowed,) + doc.items[1:]),))
    built = build.build_return(rmap, g, PARAMS)
    assert any("no code for 'single'" in p.message for p in built.problems)


# ---------------------------------------------------------------- mapping files and ids

def write_map(tmp_path, body):
    folder = tmp_path / "ty2026"
    folder.mkdir()
    (folder / "return.toml").write_text((STANDIN_MAP / "ty2026" / "return.toml").read_text()
                                        .replace('["standin1040", "standinw2"]', '["doc"]'))
    (folder / "doc.toml").write_text(body)
    return tmp_path


@pytest.mark.parametrize("body, complaint", [
    ('name = "D"\n[[item]]\nxml = "A"\nfact = "/agi"\nvalue = "1"\n', "exactly one of"),
    ('name = "D"\n[[item]]\nxml = "A"\n', "exactly one of"),
    ('name = "D"\n[[item]]\nxml = "A"\nfact = "/agi"\ntype = "money"\n', "unknown type"),
    ('name = "D"\n[[item]]\nxml = "A"\nfact = "/agi"\nfcat = "typo"\n', "unknown keys"),
    ('name = "D"\n[[item]]\nxml = "A"\nfact = "/agi"\ntype = "code"\n', "codes table"),
    ('name = "D"\n[[item]]\nfact = "/agi"\n', "no xml name"),
    ('[[item]]\nxml = "A"\nfact = "/agi"\n', "no document name"),
])
def test_mistakes_in_a_mapping_file_are_caught_on_load(tmp_path, body, complaint):
    with pytest.raises(mapping.MappingError, match=complaint):
        mapping.load(root=write_map(tmp_path, body))


def test_facts_missing_from_the_rules_are_reported(tmp_path, dictionary):
    rmap = mapping.load(root=write_map(tmp_path, 'name = "D"\neach = "/formW2s"\n[[item]]\nxml = "A"\nfact = "noSuchFact"\n'
                                                 '[[item]]\nxml = "B"\nfact = "/alsoMissing"\n'))
    assert mapping.check_facts(rmap, dictionary) == ["D/A: /formW2s/*/noSuchFact", "D/B: /alsoMissing"]


def test_submission_id():
    assert package.submission_id("007777", datetime.date(2013, 9, 11), 1060) == "00777720132540001060"   # IRS's example
    assert len(package.submission_id("123456", datetime.date(2028, 12, 31), 9_999_999)) == 20
    for efin, seq in (("12345", 1), ("12345a", 1), ("123456", 10_000_000), ("123456", -1)):
        with pytest.raises(ValueError):
            package.submission_id(efin, datetime.date(2027, 1, 1), seq)


def test_schemas_missing_is_a_clear_message(tmp_path):
    with pytest.raises(schema.SchemasMissing, match="e-Services secure mailbox"):
        schema.schema_root(tmp_path)
