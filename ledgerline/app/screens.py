"""How the entry screens are laid out. Everything else about a field (type, limits, choices)
comes from the fact dictionary, so a rule change shows up here without touching this file."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Items:
    collection: str            # e.g. "/formW2s"
    label: str                 # what one item is called
    first: tuple[str, ...] = ()  # item fields shown up front, in order; the rest go under "More"
    fixed: bool = False        # items cannot be added or removed (the two filers)
    title: tuple[str, ...] = ()  # item fields used to name an item in lists
    heading: str = ""          # heading over the list; the label with an "s" when empty


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    top: tuple[str, ...] = ()        # return-level facts shown up front
    items: tuple[Items, ...] = ()
    modules: tuple[str, ...] = ()    # other return-level entries of these rule modules go under "More"
    note: str = ""


SECTIONS = (
    Section("taxpayers", "Taxpayers",
            top=("/maritalStatus", "/filingStatus", "/address", "/phone", "/email"),
            items=(Items("/filers", "Filer", fixed=True, title=("firstName", "lastName"),
                         first=("firstName", "writableMiddleInitial", "lastName", "tin", "dateOfBirth", "occupation",
                                "isUsCitizenFullYear", "canBeClaimed", "isBlind", "isDisabled", "isStudent")),),
            modules=("filers", "filingStatus"),
            note="Choose a marital status of married or widowed to enter a spouse."),
    Section("dependents", "Dependents",
            items=(Items("/familyAndHousehold", "Person", title=("firstName", "lastName"),
                         first=("firstName", "lastName", "tin", "dateOfBirth", "relationshipCategory",
                                "childRelationship", "residencyDuration", "tpClaims")),),
            modules=("familyAndHousehold", "ctcOdc", "eitc", "dependentsBenefitSplit")),
    Section("w2", "W-2 wages",
            items=(Items("/formW2s", "W-2", heading="Forms W-2", title=("employerName",),
                         first=("filer", "employerName", "ein", "writableWages", "writableFederalWithholding",
                                "writableOasdiWages", "writableOasdiWithholding", "writableMedicareWages",
                                "writableMedicareWithholding", "writableOasdiTips", "writableDependentCareBenefits",
                                "retirementPlan", "statutoryEmployee", "thirdPartySickPay", "writableStateWages",
                                "writableStateWithholding", "writableLocalWithholding", "writableLocality")),),
            modules=("formW2s",)),
    Section("interest", "Interest",
            items=(Items("/interestReports", "Interest statement", title=("payer",),
                         first=("filer", "has1099", "payer", "payer/tin", "writable1099Amount", "no1099Amount",
                                "writableInterestOnGovernmentBonds", "writableTaxExemptInterest", "writableTaxWithheld")),),
            modules=("interest",)),
    Section("investments", "Dividends and sales of stock",
            top=("/shortTermCapitalLossCarryover", "/longTermCapitalLossCarryover"),
            items=(Items("/form1099Divs", "1099-DIV", heading="Forms 1099-DIV", title=("payer",),
                         first=("filer", "payer", "payerTin", "writableOrdinaryDividends", "writableQualifiedDividends",
                                "writableCapitalGainDistributions", "writableFederalWithholding",
                                "writableSection199ADividends", "writableForeignTaxPaid",
                                "writableExemptInterestDividends")),
                   Items("/capitalSales", "Sale (1099-B)", heading="Sales (Form 1099-B, Form 8949)", title=("description",),
                         first=("filer", "broker", "description", "dateAcquired", "dateSold", "term", "basisReporting",
                                "writableProceeds", "writableCostBasis", "writableAdjustment",
                                "writableFederalWithholding"))),
            modules=("investments",),
            note="Enter each sale, or one row per Form 8949 category using the broker's totals. Collectibles, "
                 "section 1250 gain, the foreign tax credit and the net investment income tax are not computed."),
    Section("retirement", "Retirement and Social Security",
            items=(Items("/form1099Rs", "1099-R", heading="Forms 1099-R", title=("payer",),
                         first=("filer", "payer", "payer/tin", "writableGrossDistribution", "writableTaxableAmount",
                                "writableTaxableAmountNotDetermined", "writableTotalDistribution",
                                "writableDistributionCode", "iraSepSimple", "writableFederalWithholding",
                                "writableStateTaxWithheld")),
                   Items("/socialSecurityReports", "SSA-1099 or RRB-1099", heading="Forms SSA-1099 and RRB-1099",
                         first=("filer", "ssaNetBenefits", "rrbNetBenefits", "writableSsaFederalTaxWithheld",
                                "writableRrbFederalTaxWithheld"))),
            modules=("form1099Rs", "socialSecurity", "elderlyAndDisabled")),
    Section("other-income", "Unemployment and other income",
            items=(Items("/form1099Gs", "1099-G", heading="Forms 1099-G", title=("payer",),
                         first=("filer", "has1099", "payer", "payer/tin", "amount", "repaid", "writableFederalTaxWithheld")),
                   Items("/form1099Miscs", "1099-MISC", heading="Forms 1099-MISC", title=("payer",),
                         first=("filer", "payer", "payer/tin", "writableOtherIncome", "writableFederalWithholding"))),
            modules=("unemployment", "form1099Misc", "income")),
    Section("business", "Self-employment",
            items=(Items("/businesses", "Business", heading="Businesses", title=("name",),
                         first=("filer", "name", "principalBusinessCode", "materiallyParticipated", "otherReceipts", "returnsAndAllowances", "costOfGoodsSold",
                                "otherBusinessIncome", "advertising", "carAndTruckExpenses", "commissionsAndFees",
                                "contractLabor", "insurance", "interestPaid", "legalAndProfessional", "officeExpense",
                                "rentOrLease", "repairsAndMaintenance", "supplies", "taxesAndLicenses", "travel",
                                "deductibleMeals", "utilities", "wagesPaid", "otherExpenses")),
                   Items("/form1099Necs", "1099-NEC", heading="Forms 1099-NEC", title=("payer",),
                         first=("business", "payer", "payerTin", "writableAmount", "writableFederalWithholding")),
                   Items("/form1099Ks", "1099-K", heading="Forms 1099-K", title=("payer",),
                         first=("business", "payer", "payerTin", "writableAmount", "writableFederalWithholding"))),
            modules=("selfEmployment",),
            note="A simple sole proprietor only. No depreciation, home office or business loss. Add the business "
                 "first, then each Form 1099-NEC and 1099-K and choose the business it belongs to. Income with "
                 "no 1099 goes in the business's own receipts line."),
    Section("schedule-1a", "Tips, overtime, car loan interest",
            top=("/primaryFilerQualifiedTipsWritable", "/secondaryFilerQualifiedTipsWritable",
                 "/primaryFilerQualifiedOvertimeWritable", "/secondaryFilerQualifiedOvertimeWritable",
                 "/primaryFilerSsnEmploymentValidity", "/secondaryFilerSsnEmploymentValidity"),
            items=(Items("/carLoans", "Vehicle loan", first=("vin", "interestPaid"), title=("vin",)),),
            modules=("schedule1A",),
            note="Enter only amounts that already meet the qualified tests. The senior deduction is automatic."),
    Section("education", "Education credits",
            top=("/refundableAmericanOpportunityCreditBarred",),
            items=(Items("/students", "Student", title=("fullName",),
                         first=("fullName", "tin", "creditType", "qualifiedExpenses", "institutionName", "institutionEin",
                                "received1098T", "aotcClaimedFourPriorYears", "atLeastHalfTime",
                                "completedFourYearsBeforeYear", "felonyDrugConviction")),),
            modules=("educationCredits",)),
    Section("adjustments", "Adjustments and savings",
            top=("/hadStudentLoanInterestPayments", "/studentLoansQualify", "/studentLoanInterestAmount",
                 "/wasK12Educators", "/primaryEducatorExpensesWritable", "/secondaryEducatorExpensesWritable",
                 "/paidEstimatedTaxesOrFromLastYear", "/estimatedTaxPaymentWritable", "/charitableCashContributions"),
            items=(Items("/hsaDistributions", "HSA distribution",
                         first=("filer", "writableTrusteeName", "writableGrossDistribution", "hsaDistributionCode",
                                "writableQualifiedMedExpenses")),),
            modules=("studentLoanAdjustment", "educatorAdjustment", "estimatedPayments", "hsa", "saversCredits")),
    Section("care", "Dependent care",
            items=(Items("/cdccCareProviders", "Care provider", title=("writableOrganizationName", "writableLastName"),
                         first=("writableIsOrganization", "writableOrganizationName", "writableFirstName",
                                "writableLastName", "writableAddress", "writableTin", "writableEin",
                                "writableAmountPaidForCare")),),
            modules=("cdcc",)),
    Section("health", "Marketplace health insurance",
            items=(Items("/1095As", "Form 1095-A", heading="Forms 1095-A", first=("policyNumber", "marketplaceState", "writablePtcAnnualPremium",
                                                             "writableSlcspAnnualPremium", "writableAptcAnnualAmount")),),
            modules=("ptc", "spouseSection"),
            note="Follows the IRS draft 2026 Form 8962 instructions: no credit over 400 percent of the poverty line, "
                 "and excess advance payments are repaid in full. Check against the final form."),
    Section("ohio", "Ohio",
            top=("/ohioSchoolDistrictNumber", "/ohioTaxWithheld", "/ohioSchoolDistrictTaxWithheld",
                 "/ohioEstimatedPayments", "/ohioSchoolDistrictEstimatedPayments", "/ohioRetirementIncome",
                 "/ohioSpousesEachHaveQualifyingIncome", "/ohioFederalObligationInterest",
                 "/ohioNonOhioMunicipalInterest", "/ohioTaxableStateRefunds", "/ohioMilitaryPayDeduction",
                 "/ohioDisabilityAndSurvivorBenefits", "/ohio529Contributions", "/ohioMedicalExpenseDeduction",
                 "/ohioOtherAdditions", "/ohioOtherDeductions", "/ohioOtherNonrefundableCredits",
                 "/ohioResidentCredit", "/ohioRefundableCredits", "/ohioInterestPenalty", "/ohioUseTax"),
            note="Full-year Ohio residents in one school district. The district's rate and tax base are filled "
                 "in from the 2026 table when you enter its number."),
    Section("refund", "Refund or payment",
            top=("/refundViaAch", "/payViaAch", "/bankAccount", "/achPaymentDate"),
            modules=("paymentMethod", "refundPrefs")),
    Section("preparer", "Preparer, Form 8879, Form 8867",
            top=("/paidPreparerName", "/paidPreparerPtin", "/paidPreparerIsSelfEmployed", "/paidPreparerFirmName",
                 "/paidPreparerFirmEin", "/paidPreparerFirmAddress", "/paidPreparerPhone", "/eroEfin", "/eroPin",
                 "/primaryFilerPinEntry", "/primaryFilerSignaturePin", "/primaryFilerSigned8879On",
                 "/secondaryFilerPinEntry", "/secondaryFilerSignaturePin", "/secondaryFilerSigned8879On",
                 "/form8867DocumentsReliedOn") + tuple(
                f"/form8867Line{n}" for n in ("1", "2", "3", "4a", "4b", "4c", "5", "6", "7a", "7b", "8", "9a", "9b", "9c",
                                              "10a", "10b", "11", "12", "13a", "13b", "14", "15"))),
)
BY_KEY = {s.key: s for s in SECTIONS}
# The side menu: sections grouped the way a return is worked through.
NAV = (("Client", ("taxpayers", "dependents")),
       ("Income", ("w2", "interest", "investments", "retirement", "other-income", "business")),
       ("Deductions and credits", ("schedule-1a", "education", "adjustments", "care", "health")),
       ("State", ("ohio",)),
       ("Finish", ("refund", "preparer")))
assert {k for _, keys in NAV for k in keys} == set(BY_KEY), "every section belongs in the menu exactly once"

# Figures shown beside every screen: (fact, label)
SUMMARY = (("/agi", "Adjusted gross income"), ("/taxableIncome", "Taxable income"), ("/totalTax", "Federal tax"),
           ("/totalPayments", "Federal payments and credits"), ("/overpayment", "Federal refund"),
           ("/balanceDue", "Federal amount owed"), ("/ohioTotalTax", "Ohio tax"), ("/ohioOverpayment", "Ohio refund"),
           ("/ohioTaxDue", "Ohio amount owed"), ("/sd100Tax", "School district tax"))
# Figures the "questions still needed" list works toward.
TARGETS = ("/totalTax", "/totalPayments", "/overpayment", "/balanceDue", "/ohioTotalTax", "/sd100Tax")
# Boolean facts that, when true, mean the return should not be filed from this software as it stands.
PROBLEMS = (("/selfEmploymentOutOfScope", "Self-employment facts are outside what the software supports "
                                          "(a loss, high income, or no material participation)."),
            ("/educationCreditProblem", "An education credit was entered but a test for it fails."),
            ("/investmentsOutOfScope", "Investment facts are outside what the software supports (collectibles, "
                                       "section 1250 or 1202 gain, or income high enough for the net investment "
                                       "income tax)."),
            ("/foreignTaxPaidNotClaimed", "Foreign tax paid was entered from a 1099-DIV. The foreign tax credit is not "
                                          "computed, so the return as figured does not claim it."),
            ("/capitalLossExceedsLimit", "The capital loss is over the yearly limit. Work out the carryover to next "
                                         "year by hand; the software does not."))


# Plainer names where the dictionary's own name is missing or terse. Looked up by the fact's full
# path first ("/formW2s/*/filer"), then by its last part ("tin").
LABELS = {
    "tin": "SSN or ITIN", "writableTin": "SSN or ITIN", "ein": "Employer identification number (EIN)",
    "filer": "Whose is this", "payer": "Payer's name", "payer/tin": "Payer's TIN", "has1099": "A Form 1099 was received",
    "writableMiddleInitial": "Middle initial",
    "/filers/*/isUsCitizenFullYear": "U.S. citizen all year", "/filers/*/canBeClaimed": "Can be claimed as a dependent by someone else",
    "/filers/*/isBlind": "Blind", "/filers/*/isDisabled": "Disabled", "/filers/*/isStudent": "Full-time student",
    "/primaryFilerSsnEmploymentValidity": "Primary filer's Social Security card: valid for work?",
    "/secondaryFilerSsnEmploymentValidity": "Spouse's Social Security card: valid for work?",
    "/familyAndHousehold/*/relationshipCategory": "Relationship group",
    "/familyAndHousehold/*/childRelationship": "Relationship (children and their descendants)",
    "/familyAndHousehold/*/residencyDuration": "How long they lived with the taxpayer",
    "/familyAndHousehold/*/tpClaims": "The taxpayer claims this person",
    "/familyAndHousehold/*/tinType": "Type of taxpayer ID this person has",
    "/familyAndHousehold/*/ssnEmploymentValidity": "Wording printed on this person's Social Security card",
    "/familyAndHousehold/*/ssnOnlyForFederallyFundedBenefit": "SSN was issued only to receive a federally funded benefit",
    "/familyAndHousehold/*/isUsCitizenFullYear": "U.S. citizen all year",
    "/familyAndHousehold/*/writableUsNational": "U.S. national",
    "/familyAndHousehold/*/writableUsResident": "U.S. resident",
    "/familyAndHousehold/*/writableCanadaMexicoResident": "Resident of Canada or Mexico",
    "/familyAndHousehold/*/monthsLivedWithTPInUS": "Months lived with the taxpayer in the United States",
    "/familyAndHousehold/*/married": "This person was married at the end of the year",
    "/familyAndHousehold/*/writableJointReturn": "This person is filing a joint return",
    "/familyAndHousehold/*/permanentTotalDisability": "Permanently and totally disabled",
    "/familyAndHousehold/*/ownSupport": "This person paid more than half of their own living expenses",
    "/familyAndHousehold/*/grossIncomeTest": "This person's gross income was under the limit for a qualifying relative",
    "/familyAndHousehold/*/writableQrSupportTest": "The filers paid more than half of this person's living expenses",
    "/familyAndHousehold/*/writableCouldBeQualifyingChildOfAnother": "Someone else also qualifies to claim this person as their qualifying child",
    "/familyAndHousehold/*/writablePotentialClaimerMustFile": "That other person is required to file a return",
    "/familyAndHousehold/*/writablePotentialClaimerDidFile": "That other person is filing a return",
    "/familyAndHousehold/*/writablePotentialClaimerFiledOnlyForRefund": "That other person is filing only to get a refund of tax withheld",
    "/familyAndHousehold/*/hasOtherBiologicalOrAdoptiveParent": "Has another biological or adoptive parent besides the filers on this return",
    "/familyAndHousehold/*/biologicalOrAdoptiveParentsLiving": "This person's biological or adoptive parents are living",
    "/familyAndHousehold/*/inParentsCustody": "On July 2, still in the legal custody of a biological or adoptive parent",
    "/familyAndHousehold/*/parentalSituation": "Situation with the other biological or adoptive parent at the end of the year",
    "/familyAndHousehold/*/parentalSupport": "The taxpayer and/or the other parent paid more than half of this child's support",
    "/familyAndHousehold/*/livedWithTpOrOtherBiologicalOrAdoptiveParentMoreThanSixMonths": "Lived with the taxpayer and/or the other parent for more than six months",
    "/familyAndHousehold/*/nightsWithTpVsOtherParent": "Nights with the taxpayer compared with the other parent",
    "/familyAndHousehold/*/tpAgiHigherThanOtherParent": "The taxpayer's AGI is higher than the other parent's",
    "/familyAndHousehold/*/whichParentNotClaiming": "Who signed Form 8332 or another written declaration not to claim this child",
    "/familyAndHousehold/*/parentsMeetReqsRuleForChildrenOfDivorcedParents": "The parents meet the rule for children of divorced or separated parents",
    "/familyAndHousehold/*/nonParentalSomeParentNotClaiming": "A parent signed Form 8332 or another written declaration not to claim this person",
    "/familyAndHousehold/*/specialRuleAgiTest": "The filers' AGI is higher than the custodial parent's AGI",
    "/familyAndHousehold/*/specialRuleChildUsedByCustodialParentAsQP": "The custodial parent is using this child for head of household, the dependent care credit or EITC",
    "/filingStatusChoice": "Filing status the couple wants",
    "/livedTogetherAllYearWithSpouse": "The spouses lived together all year",
    "/spouseLivedTogetherMonths": "How long the spouses lived together during the year",
    "/receivedImproperClaims": "Since 2015 the IRS denied or reduced the CTC, ACTC or ODC for a reason other than a math error",
    "/receivedImproperClaimsNotice": "IRS letter barring the CTC or ODC: for how many years",
    "/improperClaimsNoticeExpired": "The waiting period in the IRS notice has passed",
    "/hasFiledCtcOdcSinceNoticeExpired": "Took the credit again (with Form 8862) since the IRS denied or reduced it",
    "/eitcReceivedImproperClaimsNotice": "IRS letter barring the EITC: for how many years",
    "/eitcQcOfAnother": "A filer could be someone else's qualifying child for the EITC",
    "/eitcQcOfAnotherIsFiling": "That other person is filing a return",
    "/eitcQcOfAnotherRequiredToFile": "That other person is required to file",
    "/eitcQcOfAnotherIsFilingRefundOnly": "That other person is filing only to get a refund",
    "/hasForeignAccounts": "Had a financial account in a foreign country",
    "/hasForeignTrustsTransactions": "Received a distribution from or transferred to a foreign trust",
    "/isForeignTrustsGrantor": "Was the grantor of a foreign trust",
    "/hasCdccCarryoverAmountFromPriorTaxYear": "Dependent care benefits from last year were carried forward and used before March 15",
    "/formW2s/*/filer": "Employee", "/formW2s/*/ein": "Employer identification number (box b)",
    "/formW2s/*/employerName": "Employer's name (box c)", "/formW2s/*/writableWages": "Wages (box 1)",
    "/formW2s/*/writableFederalWithholding": "Federal income tax withheld (box 2)",
    "/formW2s/*/writableOasdiWages": "Social Security wages (box 3)",
    "/formW2s/*/writableOasdiWithholding": "Social Security tax withheld (box 4)",
    "/formW2s/*/writableMedicareWages": "Medicare wages (box 5)",
    "/formW2s/*/writableMedicareWithholding": "Medicare tax withheld (box 6)",
    "/formW2s/*/writableOasdiTips": "Social Security tips (box 7)",
    "/formW2s/*/writableDependentCareBenefits": "Dependent care benefits (box 10)",
    "/formW2s/*/retirementPlan": "Retirement plan (box 13)", "/formW2s/*/statutoryEmployee": "Statutory employee (box 13)",
    "/formW2s/*/thirdPartySickPay": "Third-party sick pay (box 13)",
    "/formW2s/*/writableStateWages": "State wages (box 16)", "/formW2s/*/writableStateWithholding": "State income tax (box 17)",
    "/formW2s/*/writableLocalWithholding": "Local income tax (box 19)", "/formW2s/*/writableLocality": "Locality name (box 20)",
    "/interestReports/*/filer": "Whose interest this is", "/interestReports/*/writable1099Amount": "Interest income (1099-INT box 1)",
    "/interestReports/*/no1099Amount": "Taxable interest with no Form 1099",
    "/interestReports/*/writableInterestOnGovernmentBonds": "Interest on U.S. savings bonds and Treasury obligations (box 3)",
    "/interestReports/*/writableTaxExemptInterest": "Tax-exempt interest (box 8)",
    "/interestReports/*/writableTaxWithheld": "Federal income tax withheld (box 4)",
    "/form1099Rs/*/filer": "Recipient", "/form1099Rs/*/payer": "Payer's name", "/form1099Rs/*/payer/tin": "Payer's TIN",
    "/form1099Rs/*/writableGrossDistribution": "Gross distribution (box 1)",
    "/form1099Rs/*/writableTaxableAmount": "Taxable amount (box 2a)",
    "/form1099Rs/*/writableTaxableAmountNotDetermined": "Taxable amount not determined (box 2b)",
    "/form1099Rs/*/writableTotalDistribution": "Total distribution (box 2b)",
    "/form1099Rs/*/writableDistributionCode": "Distribution code (box 7)",
    "/form1099Rs/*/iraSepSimple": "IRA/SEP/SIMPLE (box 7)",
    "/form1099Rs/*/writableFederalWithholding": "Federal income tax withheld (box 4)",
    "/form1099Rs/*/writableStateTaxWithheld": "State tax withheld (box 14)",
    "/socialSecurityReports/*/filer": "Whose benefits these are",
    "/socialSecurityReports/*/ssaNetBenefits": "SSA-1099 net benefits (box 5)",
    "/socialSecurityReports/*/rrbNetBenefits": "RRB-1099 net benefits (box 5)",
    "/socialSecurityReports/*/writableSsaFederalTaxWithheld": "SSA-1099 federal tax withheld (box 6)",
    "/socialSecurityReports/*/writableRrbFederalTaxWithheld": "RRB-1099 federal tax withheld (box 10)",
    "/form1099Necs/*/business": "Business this 1099-NEC belongs to",
    "/form1099Ks/*/business": "Business this 1099-K belongs to",
    "/form1099Ks/*/payer": "Filer's name (the payment company)", "/form1099Ks/*/payerTin": "Filer's TIN",
    "payerTin": "Payer's TIN",
    "/form1099Gs/*/filer": "Recipient", "/form1099Gs/*/amount": "Unemployment compensation (box 1)",
    "/form1099Gs/*/repaid": "Amount repaid in the same year",
    "/form1099Gs/*/writableFederalTaxWithheld": "Federal income tax withheld (box 4)",
    "/form1099Miscs/*/filer": "Recipient", "/form1099Miscs/*/writableOtherIncome": "Other income (box 3)",
    "/form1099Miscs/*/writableFederalWithholding": "Federal income tax withheld (box 4)",
    "/primaryFilerQualifiedTipsWritable": "Primary filer: qualified tips",
    "/secondaryFilerQualifiedTipsWritable": "Spouse: qualified tips",
    "/primaryFilerQualifiedOvertimeWritable": "Primary filer: qualified overtime (the premium part only)",
    "/secondaryFilerQualifiedOvertimeWritable": "Spouse: qualified overtime (the premium part only)",
    "/hadStudentLoanInterestPayments": "Paid student loan interest", "/studentLoansQualify": "The loans qualify",
    "/studentLoanInterestAmount": "Student loan interest paid", "/wasK12Educators": "K-12 educator on the return",
    "/primaryEducatorExpensesWritable": "Primary filer: educator expenses",
    "/secondaryEducatorExpensesWritable": "Spouse: educator expenses",
    "/paidEstimatedTaxesOrFromLastYear": "Made estimated payments or applied last year's refund",
    "/estimatedTaxPaymentWritable": "Estimated tax payments and amount applied from last year",
    "/hsaDistributions/*/filer": "Account holder", "/hsaDistributions/*/writableTrusteeName": "Trustee's name",
    "/hsaDistributions/*/writableGrossDistribution": "Gross distribution (1099-SA box 1)",
    "/hsaDistributions/*/hsaDistributionCode": "Distribution code (1099-SA box 3)",
    "/hsaDistributions/*/writableQualifiedMedExpenses": "Amount used for qualified medical expenses",
    "/cdccCareProviders/*/writableIsOrganization": "The provider is an organization",
    "/cdccCareProviders/*/writableOrganizationName": "Organization's name",
    "/cdccCareProviders/*/writableAmountPaidForCare": "Amount paid to this provider",
    "/1095As/*/policyNumber": "Marketplace policy number (box 2)", "/1095As/*/marketplaceState": "Marketplace state",
    "/1095As/*/writablePtcAnnualPremium": "Annual enrollment premiums (line 33A)",
    "/1095As/*/writableSlcspAnnualPremium": "Annual second lowest cost silver plan premium (line 33B)",
    "/1095As/*/writableAptcAnnualAmount": "Annual advance payment of the credit (line 33C)",
    "/refundViaAch": "Refund by direct deposit", "/payViaAch": "Pay the balance by direct debit",
    "/bankAccount": "Bank account", "/achPaymentDate": "Direct debit date",
}
# The spouse block is shown only when one of these marital statuses is chosen or spouse entries exist.
SPOUSE_STATUSES = ("married", "widowed")


def hidden(key: str) -> bool:
    """Direct File screen-flow and import bookkeeping that a preparer never fills in by hand."""
    k = key.rsplit("/", 1)[-1]
    return (k.startswith(("imported", "isImported", "hasSeen", "flow", "offered", "BOX14_")) or k.endswith("IsDone")
            or "FeatureFlag" in k or k.isupper() or k in ("todayOverride", "aboutYouDataWasSaved", "isResubmitting",
                                                           "directFileLanguagePreference", "lastYearAgiFromOLA", "has1095AInIRDAS",
                                                           "showMFJDChoiceBDynamic", "incomeSourcesSupported",
                                                           "hasSome1099rFormsBeforeSectionEnabled", "hasCompleted1099RSection",
                                                           "hasCompletedApfSection", "wantsCustomLanguage",
                                                           "languagePreference", "wantsCommsFormat", "commsFormat",
                                                           "MFSSpouseFilingReturn", "partYearYonkersResident"))
