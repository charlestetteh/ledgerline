"""Forms 1099-DIV, 1099-B (Schedule D), 1099-NEC and 1099-K. Every figure is worked by hand in
the comments, from the 2026 rate schedule (single: 10% to 12,400, 12% to 50,400, 22% to 105,700,
24% to 201,775, 32% to 256,225, 35% to 640,600) and Rev. Proc. 2025-32 section 4.03 (single:
0% rate to 49,450 of taxable income, 15% to 545,500). The starting return is a single filer with
one W-2 of 52,000 and 5,200 withheld; standard deduction 16,100."""
from decimal import Decimal as D

import pytest

from ledgerline.needs import missing
from test_mef import dictionary, simple  # noqa: F401  (dictionary is a fixture)


def add(g, collection, item, **facts):
    ids = list(g.get(collection).ids) if g.result(collection).has_value else []
    g.set(collection, ids + [item])
    for k, v in facts.items():
        g.set(f"{collection}/#{item}/{k}", v)


def sale(g, item, term, proceeds, basis, **more):
    add(g, "/capitalSales", item, filer="primary", term=term, writableProceeds=proceeds, writableCostBasis=basis,
        **more)


def test_nothing_entered_changes_nothing(dictionary):
    g = simple(dictionary)
    assert g.get("/usesQdcgWorksheet") is False
    assert g.get("/tentativeTaxFromTaxableIncome") == g.get("/regularTaxOnTaxableIncome") == D(4063)
    assert g.get("/investmentsOutOfScope") is False and g.get("/scheduleDRequired") is False


def test_dividends_inside_the_zero_rate(dictionary):
    g = simple(dictionary)
    add(g, "/form1099Divs", "d1", filer="primary", payer="Test Fund", writableOrdinaryDividends=2000,
        writableQualifiedDividends=1500, writableCapitalGainDistributions=500, writableFederalWithholding=100,
        writableExemptInterestDividends=200)
    assert g.get("/ordinaryDividends") == D(2000) and g.get("/qualifiedDividends") == D(1500)
    assert g.get("/capitalGainsOrLosses") == D(500)       # distributions only: no Schedule D needed
    assert g.get("/scheduleDRequired") is False
    assert g.get("/scheduleBRequiredForDividends") is True
    assert g.get("/taxExemptInterest") == D(200)
    assert g.get("/agi") == D(54500)                       # 52,000 + 2,000 + 500
    assert g.get("/taxableIncome") == D(38400)
    # Worksheet: line 4 = 2,000; line 5 = 36,400; all 2,000 falls under 49,450, taxed at 0%.
    # Tax on 36,400 from the table (midpoint 36,425): 1,240 + 12% x 24,025 = 4,123.
    assert g.get("/qdcgAmountAtZeroRate") == D(2000)
    assert g.get("/tentativeTaxFromTaxableIncome") == D(4123)
    assert g.get("/regularTaxOnTaxableIncome") == D(4363)  # midpoint 38,425: 1,240 + 12% x 26,025
    assert g.get("/totalWithholding") == D(5300)
    assert g.get("/overpayment") == D(1177)


def test_sales_netting_and_the_15_percent_rate(dictionary):
    g = simple(dictionary)
    sale(g, "s1", "longTerm", 50000, 30000, description="100 sh Test Corp", basisReporting="basisReportedToIrs")
    sale(g, "s2", "shortTerm", 3000, 5000)
    assert g.get("/netShortTermCapitalGainOrLoss") == D(-2000)
    assert g.get("/netLongTermCapitalGainOrLoss") == D(20000)
    assert g.get("/capitalGainsOrLosses") == D(18000)
    assert g.get("/scheduleDRequired") is True
    assert g.get("/taxableIncome") == D(53900)             # 70,000 - 16,100
    # line 3 = smaller of 20,000 and 18,000 = 18,000; line 5 = 35,900.
    # 0% on 49,450 - 35,900 = 13,550; 15% on the other 4,450 = 667.50; tax on 35,900 = 4,063.
    assert g.get("/netCapitalGainForTax") == D(18000)
    assert g.get("/qdcgAmountAtZeroRate") == D(13550)
    assert g.get("/qdcgAmountAt15PercentRate") == D(4450)
    assert g.get("/qdcgAmountAt20PercentRate") == 0
    assert g.get("/tentativeTaxFromTaxableIncome") == D(4731)


def test_wash_sale_adjustment_and_withholding(dictionary):
    g = simple(dictionary)
    sale(g, "s1", "shortTerm", 4000, 5000, writableAdjustment=600, writableFederalWithholding=50)
    assert g.get("/capitalSales/#s1/gainOrLoss") == D(-400)  # 4,000 - 5,000 + 600 disallowed
    assert g.get("/capitalGainsOrLosses") == D(-400)
    assert g.get("/totalWithholding") == D(5250)


def test_loss_limit_and_carryovers(dictionary):
    g = simple(dictionary)
    sale(g, "s1", "shortTerm", 2000, 12000)
    assert g.get("/scheduleDNetGainOrLoss") == D(-10000)
    assert g.get("/capitalGainsOrLosses") == D(-3000)
    assert g.get("/capitalLossExceedsLimit") is True
    assert g.get("/agi") == D(49000)
    assert g.get("/usesQdcgWorksheet") is False

    g = simple(dictionary)
    g.set("/longTermCapitalLossCarryover", 1200)
    sale(g, "s1", "longTerm", 9000, 4000)
    assert g.get("/netLongTermCapitalGainOrLoss") == D(3800)
    assert g.get("/capitalGainsOrLosses") == D(3800)


def test_20_percent_rate(dictionary):
    g = simple(dictionary)
    g.set("/formW2s/#w1/writableWages", 500000)
    sale(g, "s1", "longTerm", 150000, 50000)
    assert g.get("/taxableIncome") == D(583900)
    # line 5 = 483,900, already over 49,450, so nothing at 0%. 15% applies up to 545,500:
    # 545,500 - 483,900 = 61,600 x 15% = 9,240. The other 38,400 x 20% = 7,680.
    # Tax on 483,900: 1,240 + 4,560 + 12,166 + 23,058 + 17,424 + 35% x 227,675 (79,686.25) = 138,134.25.
    assert g.get("/qdcgAmountAt15PercentRate") == D(61600)
    assert g.get("/qdcgAmountAt20PercentRate") == D(38400)
    assert g.get("/tentativeTaxFromTaxableIncome") == D(155054)
    assert g.get("/niitMayApply") is True and g.get("/investmentsOutOfScope") is True


def test_section_199a_dividends(dictionary):
    g = simple(dictionary)
    add(g, "/form1099Divs", "d1", filer="primary", writableOrdinaryDividends=1000, writableSection199ADividends=1000)
    assert g.get("/qualifiedBusinessIncomeDeduction") == D(200)
    assert g.get("/taxableIncome") == D(36700)             # 53,000 - 16,100 - 200


def test_flags(dictionary):
    g = simple(dictionary)
    add(g, "/form1099Divs", "d1", filer="primary", writableOrdinaryDividends=100, writableForeignTaxPaid=12)
    assert g.get("/foreignTaxPaidNotClaimed") is True and g.get("/investmentsOutOfScope") is False
    g.set("/form1099Divs/#d1/writableCollectiblesGain", 5)
    assert g.get("/investmentsOutOfScope") is True


def test_1099_nec_and_k_forms_feed_their_own_business(dictionary):
    g = simple(dictionary)
    g.set("/businesses", ["b1", "b2"])
    for b in ("b1", "b2"):
        g.set(f"/businesses/#{b}/filer", "primary")
        g.set(f"/businesses/#{b}/materiallyParticipated", True)
    add(g, "/form1099Necs", "n1", business="b1", payer="Client One", writableAmount=7000,
        writableFederalWithholding=300)
    add(g, "/form1099Necs", "n2", business="b2", payer="Client Two", writableAmount=2500)
    add(g, "/form1099Necs", "n3", business="b1", payer="Client Three", writableAmount=1000)
    add(g, "/form1099Ks", "k1", business="b2", payer="Test Payments", writableAmount=4000)
    g.set("/businesses/#b1/otherReceipts", 500)
    g.set("/businesses/#b2/supplies", 1500)
    assert g.get("/businesses/#b1/receipts1099Nec") == D(8000)
    assert g.get("/businesses/#b1/grossReceipts") == D(8500)
    assert g.get("/businesses/#b2/receipts1099Nec") == D(2500)
    assert g.get("/businesses/#b2/receipts1099K") == D(4000)
    assert g.get("/businesses/#b2/netProfit") == D(5000)
    assert g.get("/businessIncome") == D(13500)
    assert g.get("/totalWithholding") == D(5500)            # 5,200 on the W-2 + 300 backup withholding


def test_a_1099_without_a_business_is_asked_for(dictionary):
    g = simple(dictionary)
    g.set("/businesses", ["b1"])
    g.set("/businesses/#b1/filer", "primary")
    g.set("/businesses/#b1/materiallyParticipated", True)
    add(g, "/form1099Necs", "n1", writableAmount=7000)
    assert not g.result("/businesses/#b1/receipts1099Nec").complete
    assert "/form1099Necs/#n1/business" in missing(g, "/totalTax")
    g.set("/form1099Necs/#n1/business", "b1")
    assert g.get("/businesses/#b1/netProfit") == D(7000)
    assert not missing(g, "/totalTax")
