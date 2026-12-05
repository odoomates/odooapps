==============================================
India - Schedule III Financial Statements
==============================================

The financial statements of a company in the form of Schedule III of the
Companies Act, 2013, on top of the Indian localization of Odoo Community
(``l10n_in``), on screen with drill-down, in PDF and in Excel:

* **Balance Sheet**: equity (share capital, reserves and surplus or other
  equity), non-current and current liabilities (borrowings, trade payables
  split between micro and small enterprises and other creditors, other
  financial liabilities, provisions, other liabilities), non-current and
  current assets (property, plant and equipment, capital work-in-progress,
  intangible assets, investments, loans and advances, trade receivables,
  inventories, cash and cash equivalents, other assets), at a date and at the
  end of the previous financial year, with note numbers.
* **Statement of Profit and Loss**: revenue from operations, other income,
  cost of materials consumed, purchases of stock-in-trade, changes in
  inventories, employee benefits expense, finance costs, depreciation and
  amortization, other expenses, exceptional items, current and deferred tax,
  profit for the period, and the earnings per share lines (to complete from
  the notes), for the period and the same period one year earlier.
* **Cash Flow Statement** by the indirect method (AS 3 / Ind AS 7): profit
  before tax, adjustments, changes in working capital, income taxes paid,
  investing and financing activities, and the cash at the beginning and the
  end of the period.
* **Trade Receivables and Trade Payables Ageing Schedules**: outstanding
  amounts by period from the due date (receivables: less than 6 months,
  6 months - 1 year, 1-2 years, 2-3 years, more than 3 years; payables: less
  than 1 year, 1-2 years, 2-3 years, more than 3 years), undisputed and
  disputed, considered good or doubtful (Division II: good, significant
  increase in credit risk, credit impaired), MSME and others, at the date and
  at the end of the previous financial year.

Division I (Accounting Standards) or Division II (Ind AS), per company and
per report. Amounts in rupees and paise, rupees, thousands, lakhs, millions or
crores, with a rounding note on the printed report.

How the accounts are placed
===========================

Every account lands on one line of Schedule III:

1. by the **Schedule III Mapping** of the company (Accounting > Configuration
   > Schedule III Mapping): an account, or a code prefix, to a line;
2. by the account of the Indian chart it comes from (``l10n_in``, both the
   general and the Schedule III charts) or its Schedule III tag;
3. by its type, for the other accounts: these are named in a notice above the
   reports, and the button "Add Unmapped Accounts" of the mapping lists them
   to check.

Banks in overdraft are short-term borrowings, customers in credit advances
received, vendors in debit advances paid (partner by partner). The MSME type
of the PAN entity of the vendor (micro, small or medium, from Indian -
Accounting) splits the trade payables; a vendor without a PAN entity is not an
MSME. An invoice or a bill marked disputed (the dispute flag of the
follow-ups, also leaving it out of the payment reminders) goes to the disputed
rows; an invoice is given a credit quality in the Schedule III group of its
Other Info tab.

The income and expenses of the financial year are the surplus of the period,
those of earlier years the surplus brought forward: the Balance Sheet always
balances, its surplus of the period is the profit of the Statement of Profit
and Loss (the total comprehensive income in Division II), the ageing
schedules add up to the trade receivables and payables of the Balance Sheet,
and the Cash Flow Statement to the change of the cash.

Where
=====

Accounting > Reporting > India, and the India section of the report switcher
of the dynamic reports. Settings: Accounting > Settings > Schedule III
Financial Statements (division, unit of the amounts).

Companies
=========

The reports cover the companies selected in the company switcher that keep
their books on an Indian chart of accounts or have India as fiscal country;
the other companies are left out with a notice.

Dependencies
============

* ``l10n_in``: the Indian charts of accounts.
* ``om_dynamic_reports``: the report engine (screen, drill-down, PDF, Excel),
  the companies of the switcher and the shared accounting helpers.

Credits
=======

Odoo Mates, odoomates@gmail.com
