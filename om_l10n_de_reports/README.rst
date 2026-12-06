==========================================
Germany - HGB Financial Statements
==========================================

The German financial statements of the Handelsgesetzbuch on top of the German
localization of Odoo Community (``l10n_de``), built on the shared **Dynamic
Reports** engine (``om_dynamic_reports``).

Features
========

* **Bilanz (§ 266 HGB)**: assets, equity and liabilities in the layout of the
  law, for a date and the same date one year earlier.
* **Gewinn- und Verlustrechnung (§ 275 HGB)** in stepped form, by the nature
  of expense method (Gesamtkostenverfahren) or by the cost of sales method
  (Umsatzkostenverfahren), with the previous year.
* **Every account placed by the HGB tag** that the SKR03 and SKR04 charts of
  Odoo Community give it; an account without a tag takes the item of the
  account with the closest lower code (or of its type) and is listed in a
  notice.
* **Size of company** (§§ 267, 267a, 276 HGB): all items for large and
  medium-sized companies, letters and Roman numerals for small companies,
  letters only and the eight items of § 275 (5) HGB for micro companies;
  gross result (§ 276 HGB) as an option.
* **Cost of Sales Mapping**: shares of an expense account per function (cost
  of sales, selling, administration, other) for the cost of sales method.
* Drill-down to the accounts and journal items, PDF and Excel, the amount unit
  of Dynamic Reports, several companies of the company switcher (German charts
  only).

Where
=====

Accounting > Reporting > Germany: Balance Sheet (Bilanz), Income Statement
(GuV). Configuration > Accounting > Cost of Sales Mapping (Germany). Settings:
Accounting > German Financial Statements (HGB).

Not confirmed yet
=================

* The default functions of the cost of sales method (materials to cost of
  sales, advertising, travel and delivery to selling, the rest to
  administration) are a starting point to check with the tax adviser.

Credits
=======

Odoo Mates, odoomates@gmail.com
