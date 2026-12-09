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
            note="The second filer is the spouse. Leave it blank for an unmarried filer."),
    Section("dependents", "Dependents",
            items=(Items("/familyAndHousehold", "Person", title=("firstName", "lastName"),
                         first=("firstName", "lastName", "tin", "dateOfBirth", "relationshipCategory",
                                "childRelationship", "residencyDuration", "tpClaims")),),
            modules=("familyAndHousehold", "ctcOdc", "eitc", "dependentsBenefitSplit")),
    Section("w2", "W-2 wages",
            items=(Items("/formW2s", "W-2", title=("employerName",),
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
    Section("retirement", "Retirement and Social Security",
            items=(Items("/form1099Rs", "1099-R", title=("payer",),
                         first=("filer", "payer", "payer/tin", "writableGrossDistribution", "writableTaxableAmount",
                                "writableTaxableAmountNotDetermined", "writableTotalDistribution",
                                "writableDistributionCode", "iraSepSimple", "writableFederalWithholding",
                                "writableStateTaxWithheld")),
                   Items("/socialSecurityReports", "SSA-1099 or RRB-1099",
                         first=("filer", "ssaNetBenefits", "rrbNetBenefits", "writableSsaFederalTaxWithheld",
                                "writableRrbFederalTaxWithheld"))),
            modules=("form1099Rs", "socialSecurity", "elderlyAndDisabled")),
    Section("other-income", "Unemployment and other income",
            items=(Items("/form1099Gs", "1099-G", title=("payer",),
                         first=("filer", "has1099", "payer", "payer/tin", "amount", "repaid", "writableFederalTaxWithheld")),
                   Items("/form1099Miscs", "1099-MISC", title=("payer",),
                         first=("filer", "payer", "payer/tin", "writableOtherIncome", "writableFederalWithholding"))),
            modules=("unemployment", "form1099Misc", "income")),
    Section("business", "Self-employment",
            items=(Items("/businesses", "Business", title=("name",),
                         first=("filer", "name", "principalBusinessCode", "materiallyParticipated", "receipts1099Nec",
                                "receipts1099K", "otherReceipts", "returnsAndAllowances", "costOfGoodsSold",
                                "otherBusinessIncome", "advertising", "carAndTruckExpenses", "commissionsAndFees",
                                "contractLabor", "insurance", "interestPaid", "legalAndProfessional", "officeExpense",
                                "rentOrLease", "repairsAndMaintenance", "supplies", "taxesAndLicenses", "travel",
                                "deductibleMeals", "utilities", "wagesPaid", "otherExpenses")),),
            modules=("selfEmployment",),
            note="A simple sole proprietor only. No depreciation, home office or business loss."),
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
            items=(Items("/1095As", "Form 1095-A", first=("policyNumber", "marketplaceState", "writablePtcAnnualPremium",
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
            ("/educationCreditProblem", "An education credit was entered but a test for it fails."))


# Plainer names for a few entries whose dictionary name is terse.
LABELS = {"tin": "SSN or ITIN", "writableTin": "SSN or ITIN", "ein": "Employer identification number (EIN)",
          "filer": "Whose is this"}


def hidden(key: str) -> bool:
    """Direct File screen-flow and import bookkeeping that a preparer never fills in by hand."""
    k = key.rsplit("/", 1)[-1]
    return (k.startswith(("imported", "isImported", "hasSeen", "flow", "offered", "BOX14_")) or k.endswith("IsDone")
            or "FeatureFlag" in k or k.isupper() or k in ("todayOverride", "aboutYouDataWasSaved", "isResubmitting",
                                                           "directFileLanguagePreference", "lastYearAgiFromOLA"))
