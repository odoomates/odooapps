======================================================
France - Financial Statements: user guide
======================================================

Open the reports
================

Accounting > Reporting > France:

* **Balance Sheet (Bilan)**: choose the date (the end of the fiscal year by
  default). The report shows the year N at that date (gross, depreciation and
  impairment, net) and the net amounts at the end of the previous fiscal year.
* **Income Statement (Compte de résultat)**: choose the period (the fiscal year
  by default). The report shows it and the same period one year earlier.
* **VAT Return (CA3)**: choose the month or the quarter of the return (the
  last month by default).

Options: posted entries or all entries, the journals (CA3), "Hide empty
lines", amounts with decimals or in units, thousands or millions (Bilan and
Compte de résultat), the currency of the report.

Read the figures
================

* Unfold a line to see its accounts. A customer or supplier account can sit on
  both sides: the customers in credit appear under Other liabilities, the
  suppliers in debit under Other receivables.
* Click a figure to open the journal items behind it.
* PDF and Excel buttons print the report as shown; "PDF, all lines" unfolds
  every line.

How the accounts are placed
===========================

* By the longest prefix of the account code, as the Plan Comptable Général
  lays out its model statements (ANC regulation 2014-03, basic system).
* From the fiscal years beginning on 1 January 2025, the Compte de résultat
  follows the reform of ANC regulation 2022-06: disposals of fixed assets
  (757, 657) and investment grants released (747) in the operating result, no
  expense transfers, exceptional income and expenses on one line each. The
  year before is shown in the same layout; earlier years keep theirs.
* Depreciation (28) and impairment (29, 39, 49, 59) go in the depreciation
  column of the asset they belong to.
* Accounts that change side: banks (51), VAT and other tax accounts (44),
  personnel and social accounts (42, 43), group and partner current accounts
  (45), other debtors and creditors (46, 47), customers (41) and suppliers
  (40): assets when in debit, liabilities when in credit; customers and
  suppliers partner by partner.
* The income and expense accounts (classes 6 and 7) of the fiscal year make
  the profit or loss of the year; those of the fiscal years before, not
  allocated yet, the retained earnings.
* An account out of the chart (no French prefix) is shown in other
  receivables or other liabilities by its balance, or in other income or other
  expenses, and named in a notice above the report.

The CA3
=======

The CA3 reads the French tax report of the localization: the base and the VAT
of each grid, the totals and the credit or the VAT due, rounded to the euro
as the form asks. Copy the figures into the 3310-CA3 form on impots.gouv.fr;
the module files nothing.

Once filed, **Close Tax Period** (accounting managers) opens the tax closing
of the period of the report: the VAT moves to 44551 (VAT due) or 44567 (VAT
credit) in an entry to review and post, the amount rounded to the euro (cents
on 758 or 658), then the period is locked. With "Carry Forward the Tax
Credit", the credit of the closing is brought into the next return on line 22.

Several companies
=================

Select the companies in the company switcher: the Bilan and the Compte de
résultat add up the companies on a French chart of accounts (converted into
the currency of the report when needed). The CA3 is always the return of the
active company and its branches.
