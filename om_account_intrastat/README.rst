=================
Intrastat Reports
=================

This module makes the monthly Intrastat declaration of the trade in goods with other EU member states in
Odoo 20 Community Edition: the posted invoices and bills of the month become grouped declaration lines,
checked, editable and exported to CSV or Excel. It works for every member state.

It depends on Invoicing (``account``) only.

Features
========

* Commodity codes (CN8, Combined Nomenclature) with their supplementary unit; a short sample is loaded on
  install, the full list of the year is imported from a CSV or Excel file (code, description, supplementary
  unit). Codes written with spaces or dots, and codes that lost their leading zero in a spreadsheet, are read
  right; codes no longer in the list can be archived in the same import.
* The natures of transaction of the EU regulation (11 to 99) loaded on install.
* On products: commodity code (or the code of the product category, inherited by the sub-categories),
  country of origin, net mass per unit (the product weight when empty) and supplementary units per unit.
* On invoices and bills: nature of transaction, mode of transport, member state of the partner (the delivery
  address of a customer invoice, else the partner country), and a box to leave one invoice out. The incoterm
  is the invoice incoterm of Odoo. On invoice lines: commodity code, country of origin and nature of
  transaction, when one line differs from its product.
* Company defaults: nature of transaction, mode of transport, region, and how credit notes are declared:
  deducted from the flow of their invoice, declared as returns (a customer credit note is an arrival, a vendor
  credit note a dispatch, nature 21), or not declared.
* Declarations per month and flow (arrivals or dispatches): posted customer invoices and vendor bills of goods
  (no services) of the company and its branches with the same VAT number, with partners in another member
  state or in Northern Ireland (Canary Islands, Ceuta, Melilla and the other areas outside the EU VAT area are
  left out). Lines are grouped by partner country, commodity code, nature of transaction, mode of transport,
  incoterm, country of origin, partner VAT number (dispatches) and region, with the invoiced value and the
  statistical value in company currency, the net mass in kg and the supplementary units. Units of measure are
  converted to the unit of the product.
* The declaration lists what is still missing: invoice lines of goods without a commodity code (not
  declared, open them from the declaration and set the code on the line or the product), lines without net
  mass, supplementary units, country of origin, mode of transport or partner VAT number, and lines with a
  value of zero or less.
* Lines can be changed and added before the export (e.g. a statistical value with the transport costs up to
  the border); Mark as Done locks them, Reset to Draft opens them again.
* Export to Excel or CSV (semicolon separated): period, flow, commodity code, partner country (Greece is EL),
  country of origin, nature of transaction, mode of transport, delivery terms, region, partner VAT number,
  net mass, supplementary units, invoiced and statistical value, rounded to whole units (a mass under 1 kg is
  1). Each export is kept in the chatter of the declaration.

For developers
==============

A country module can add its own file format and checks without changing this module:

* ``_om_intrastat_export_formats()`` returns the formats as ``(key, label)``; add a key and define
  ``_om_intrastat_export_<key>(self)`` returning ``(file name, bytes)``.
* ``_om_intrastat_export_columns()``, ``_om_intrastat_round()``, ``_om_intrastat_country_code()`` shape the
  CSV and Excel exports.
* ``_om_intrastat_line_values(aml)``, ``_om_intrastat_group_fields()``, ``_om_intrastat_sum_fields()`` and
  ``_om_intrastat_statistical_value(aml, vals)`` build the lines; ``_om_intrastat_move_line_domain()``,
  ``_om_intrastat_countries()`` and ``_om_intrastat_is_goods()`` choose the invoice lines.
* ``_om_intrastat_issues()`` and ``_om_intrastat_check_export()`` add the checks of a member state.

Configuration
=============

* Invoicing, Configuration, Settings, Intrastat: default nature of transaction, mode of transport, region and
  the credit note choice. The company needs its country (a member state).
* Configuration, Intrastat, Commodity Codes: Import Codes with the list of the year.
* Set the commodity code, country of origin and weight on the products (Inventory tab) or the code on the
  product categories.

Usage
=====

* Invoicing, Reporting, Intrastat Declarations, New: choose the flow and the month, Compute.
* Check the warnings and the lines, change them if needed, choose Excel or CSV and Export.
* Mark as Done when the declaration is filed.
