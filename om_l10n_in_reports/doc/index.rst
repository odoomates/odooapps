=========================================================
India - Schedule III Financial Statements: user guide
=========================================================

Set up
======

Accounting > Settings > Schedule III Financial Statements:

* **Division**: Division I (companies following the Accounting Standards) or
  Division II (companies following Ind AS). Each report can switch it.
* **Amounts**: in rupees and paise, rupees, thousands, lakhs, millions or
  crores. Each report can switch it; the printed report says how the amounts
  are rounded.

Set the **MSME/Udyam Registration Type** (micro, small or medium) on the PAN
entity of the vendor (the **PAN** field of the vendor form, or Accounting,
PAN Entity): micro and small enterprises make the MSME line of the trade
payables. A vendor without a PAN entity is not an MSME.

Mark an invoice or a bill **Disputed** for an amount in dispute: this is the
dispute flag of the follow-ups (Customer Follow Up Management), shown with the
follow-up fields on a customer invoice and in the Schedule III group of the
Other Info tab on bills and credit notes. A disputed invoice is also left out
of the payment reminders. Give the invoice its **Credit quality** (good, significant increase in credit risk, credit impaired) for the
ageing schedule of the trade receivables.

Open the reports
================

Accounting > Reporting > India:

* **Balance Sheet (Schedule III)**: choose the date (the end of the financial
  year by default). The report shows the amounts at that date and at the end
  of the previous financial year.
* **Statement of Profit and Loss (Schedule III)**: choose the period (the
  financial year by default). The report shows it and the same period one
  year earlier.
* **Cash Flow Statement (Schedule III)**: choose the period.
* **Trade Receivables Ageing** and **Trade Payables Ageing (Schedule III)**:
  choose the date.

Options: Division I or II, the unit of the amounts, posted entries or all
entries, the currency of the report, "Hide empty lines", and the first note
number (Balance Sheet; the Statement of Profit and Loss numbers its notes
after those of the Balance Sheet).

Read the figures
================

* Unfold a line to see its accounts. A customer or vendor account can sit on
  both sides: the customers in credit appear as advances received, the
  vendors in debit as advances paid.
* Click a figure to open the journal items behind it.
* PDF and Excel buttons print the report as shown.
* The earnings per share lines are printed without amounts: the number of
  shares is not in the books.

How the accounts are placed
===========================

1. **Schedule III Mapping** (Accounting > Configuration): a line per account
   or per code prefix (the longest prefix wins), per company. An income or
   expense account can only go to a line of the Statement of Profit and Loss,
   a balance sheet account to a line of the Balance Sheet.
2. The accounts of the Indian charts of accounts by the account they come
   from, or by their Schedule III tag.
3. The other accounts by their type. They are named in a notice above the
   reports: click "Add Unmapped Accounts" in the mapping to add a line for
   each of them, with the line their type gives, and change it if needed.

Accounts that change side with their balance: banks (overdraft: short-term
borrowings), customers (in credit: other current liabilities), vendors (in
debit: advances), partner by partner.

The ageing schedules
====================

The open amount of each receivable and payable item at the date, by period
from its due date (or its date when it has none); the items not yet due have
a column of their own. The rows follow Schedule III: undisputed and disputed,
considered good or doubtful (Division II: good, significant increase in
credit risk, credit impaired) for the receivables, MSME and others for the
payables. The totals equal the trade receivables and payables of the Balance
Sheet.

The Cash Flow Statement
=======================

Indirect method: the profit before tax, adjusted for depreciation and
amortization, finance costs and interest and dividend income; the changes in
trade receivables, inventories, other assets, trade payables, other
liabilities and provisions; the income taxes paid. Investing activities: the
purchases and sales of fixed assets, investments and loans given, interest
and dividends received. Financing activities: share capital, borrowings and
lease liabilities raised or repaid, finance costs paid. Bank overdrafts are
borrowings. The net change equals the change of the cash and cash equivalents
of the Balance Sheet.

Several companies
=================

Select the companies in the company switcher: the reports add up the
companies on an Indian chart of accounts (converted into the currency of the
report when needed).
