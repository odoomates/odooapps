==================================
Germany - HGB Financial Statements
==================================

User guide of ``om_l10n_de_reports`` for Odoo 20.

1. Before the first statement
=============================

* The company keeps its books on SKR03 or SKR04 (``l10n_de``): the accounts of these charts carry the HGB tags
  that place them on the items of the Bilanz and the GuV.
* Accounting, Settings, **German Financial Statements (HGB)**: choose the size of the company (§ 267 / § 267a
  HGB) and the method of the income statement.
* Accounts you created yourself: give them the HGB tag of their item (Accounting, Configuration, Chart of
  Accounts, the account, Tags). Without a tag they follow the account with the closest lower code and are listed
  in a notice above the statement.

2. Balance sheet
================

Accounting, Reporting, Germany, **Balance Sheet (Bilanz)**. Choose the date; the previous year is shown next to
it. The size of company and the hiding of empty lines can be changed on the report. Click an item to see its
accounts, an account to see its journal items. PDF and Excel from the report.

3. Income statement
===================

Accounting, Reporting, Germany, **Income Statement (GuV)**. Choose the period and the method:

* **Nature of expense** (§ 275 (2) HGB): materials, personnel, depreciation, other operating expenses.
* **Cost of sales** (§ 275 (3) HGB): the operating expenses spread over cost of sales, selling, administration
  and other operating expenses. Accounting, Configuration, **Cost of Sales Mapping (Germany)** gives the share of
  an expense account per function (for example 60 % cost of sales, 40 % selling); accounts not mapped follow
  their HGB item.

Small and medium-sized companies may start with the gross result (§ 276 HGB); micro companies show the eight
items of § 275 (5) HGB.

4. Several companies
====================

The statements add up the companies of the company switcher that keep their books on a German chart, converted
into the currency of the active company; the others are named in a notice.
