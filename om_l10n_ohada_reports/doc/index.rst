============================================
OHADA - Financial Statements: user guide
============================================

Open the reports
================

Accounting > Reporting > OHADA:

* **Balance Sheet (Bilan)**: choose the date (the end of the fiscal year by
  default). The report shows the year N at that date (gross, depreciation and
  impairment, net) and the net amounts at the end of the previous fiscal year.
* **Income Statement (Compte de résultat)**: choose the period (the fiscal year
  by default). The report shows it and the same period one year earlier.
* **Cash Flow Statement (TFT)**: choose the period; the same period one year
  earlier is shown next to it.
* **Notes**: Fixed Assets (3A, 3C) for a period, Receivables and Payables by
  Maturity at a date, Items Outside Ordinary Activities (HAO) for a period.

Options: posted entries or all entries, "Hide empty lines", amounts with
decimals or in units, thousands or millions, the currency of the report. Each
line shows its REF and the number of its note in the model statements.

Read the figures
================

* Unfold a line to see its accounts. A customer or supplier account can sit on
  both sides: the customers in credit appear under Customers, advances
  received (DI), the suppliers in debit under Suppliers, advances paid (BH).
* A bank account in debit is in BS, in credit (overdraft) in DR.
* Click a figure to open the journal items behind it.
* PDF and Excel buttons print the report as shown; "PDF, all lines" unfolds
  every line.

How the accounts are placed
===========================

In this order:

#. The Statement Mapping of the company (Accounting > Configuration > OHADA):
   an account, else the longest code prefix.
#. The SYSCOHADA account the account was created from (chart of accounts of
   ``l10n_syscohada`` or of a country module), else its own code, by the
   longest prefix: class 1 equity and financial debts, class 2 fixed assets
   (28 depreciation and 29 impairment in the depreciation column of their
   asset), class 3 inventories (39 impairment), class 4 third parties on the
   side of their balance (48 HAO items, 49 impairment, 476/477 prepaid
   expenses and deferred income, 478/479 translation differences), class 5
   cash on the side of its balance (50 marketable securities, 51 items for
   collection, 564/565 discount credits, 59 impairment), classes 6, 7 and 8 on
   the lines of the Compte de résultat.
#. The type of the account: the account is then named in a notice above the
   report. "Add Unmapped Accounts" in the Statement Mapping adds them with the
   line of their type, to check and change.

The income and expense accounts of the fiscal year make the net result of the
year (CJ); those of the fiscal years before, not allocated yet, the retained
earnings (CH).

The cash flow statement
=======================

* The net cash is the cash - assets (BQ, BR, BS) less the cash - liabilities
  (DQ, DR) of the Bilan: ZA at the start of the period, ZH at its end.
* Every other account gives its movements of the period to one line. The
  income and expenses make the self-financing capacity (FA), together with the
  depreciation and the provisions booked on the balance sheet (28, 29, 15,
  19) and the gross value of the fixed assets disposed of in the entries that
  book a book value of disposal (81 accounts): the CAFG is the net result plus
  the depreciation and provisions, less the reversals, plus the book value of
  the disposals, less their proceeds.
* The proceeds of disposals (82) and the receivables on disposals (485) are
  the receipts from disposals (FI, FJ for financial assets). Investment grants
  received and their release to income (799) are FL.
* The balance sheet accounts give their change to the line of their Bilan line:
  inventories FC, receivables FD, current liabilities FE, current assets HAO
  FB, fixed assets FF/FG/FH (the investment suppliers 481/482 with them), the
  capital FK (FM when it decreases), reserves, retained earnings, net result
  and dividends payable (465) FN, borrowings FO (161, 162) or FP, their
  repayments FQ.
* The flows add up to the change in net cash: ZH equals the cash of the Bilan.
  With companies in several currencies, a difference due to the conversion
  rates is named in a notice.

The notes
=========

* **Fixed Assets (3A, 3C)**: for each fixed asset line (AE to AS) the gross
  value at the start of the period, the increases (debits), decreases
  (credits) and the closing value; the same for the depreciation and
  impairment (opening, charges, reversals and disposals, closing); the net
  value.
* **Receivables and Payables by Maturity**: the gross amounts of BH, BI, BJ,
  DI, DJ, DK and DM at the date, split by the due dates of the journal items:
  up to one year (overdue items included), one to two years, more than two
  years. Payments settle the items due first; accounts that are not
  reconciled by partner are due within one year.
* **Items Outside Ordinary Activities (HAO)**: the proceeds and the book value
  of the disposals with the gain or loss, the other HAO income and expenses,
  the employee profit-sharing and the income tax, account by account.

Several companies
=================

Select the companies in the company switcher: the reports add up the
companies on a SYSCOHADA chart of accounts (converted into the currency of the
report when needed). Companies on another chart, or on the SYSCEBNL chart of
the non-profit entities, are left out with a notice.

Not in this version
===================

The système minimal de trésorerie (SMT), SYSCEBNL statements, the other notes,
the DSF tables. The account ranges of each line are our reading of the revised
chart of accounts: check them with your accountant, and map the accounts you
place differently.
