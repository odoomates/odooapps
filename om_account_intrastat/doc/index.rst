=================
Intrastat Reports
=================

User guide of the Intrastat Reports module (``om_account_intrastat``) for
Odoo 20. It builds the monthly Intrastat declaration of your trade in goods
with other EU member states from your posted invoices and bills.

Set up the company
==================

1. Invoicing, Configuration, Settings, block **Intrastat**:

   * **Nature of Transaction**: used when an invoice sets none (11, outright
     purchase or sale, when empty).
   * **Mode of Transport**: e.g. 3 Road transport.
   * **Region**: when your member state asks for the region of origin or
     destination of the goods (in France the department).
   * **Credit Notes in Intrastat**: *Deduct in the same flow* (the credit
     note lowers the value, mass and units of its flow in the month of the
     credit note), *Declare as a return* (a customer credit note becomes an
     arrival, a vendor credit note a dispatch, with nature 21) or *Do not
     declare*.

2. The company needs its country, a member state of the European Union. The
   default incoterm of the company (same settings, Customer Invoices) is used
   for invoices without an incoterm.

Commodity codes
===============

A short sample of codes is loaded on install. Load the list of the year:

1. Invoicing, Configuration, Intrastat, **Commodity Codes**, **Import Codes**.
2. Choose a CSV (comma, semicolon or tab) or Excel file: the code in the
   first column, the description in the second, the supplementary unit in the
   third (``p/st``, ``l``, ``m2``...; empty or ``-`` when the code has none).
   Header lines and the chapter and heading lines of the nomenclature are
   skipped; spaces and dots in the codes are removed.
3. **Update Existing** rewrites the description and unit of known codes;
   **Archive Missing** archives the codes that are not in the file.

Products
========

On the **Inventory** tab of a product of type Goods, block **Intrastat**:

* **Commodity Code**: empty means the code of the product category (set it
  on the category, below its parent; sub-categories inherit it).
* **Country of Origin**.
* **Net Mass (kg)** of one unit, without packaging; empty means the Weight
  of the product.
* **Supplementary Units per Unit**: how many units of the code (pieces,
  litres...) one unit of the product counts; empty means one.

Invoices and bills
==================

Other Info tab, block **Intrastat**: nature of transaction, mode of
transport, the member state when it is not the one of the delivery address or
partner, and **Not in Intrastat** to leave out an invoice (for instance a
credit note that only corrects a price). The invoice lines have optional
columns for the commodity code, the country of origin and the nature of
transaction of one line.

Make the declaration
====================

1. Invoicing, Reporting, **Intrastat Declarations**, New.
2. Choose **Dispatches** or **Arrivals** and the month, then **Compute**.
3. The lines group the posted invoices of goods with partners in other
   member states by partner country, commodity code, nature of transaction,
   mode of transport, incoterm, country of origin, partner VAT number
   (dispatches) and region. Services, partners in your own country or outside
   the EU, and draft invoices are not declared.
4. A yellow box lists what is still missing. **Without Code** opens the
   invoice lines of goods that have no commodity code: set it on the line (or
   on the product) and **Recompute**. **Invoice Lines** opens the invoice
   lines behind the declaration.
5. Change the lines if needed, for example the statistical value with the
   transport and insurance costs up to the border. Recompute builds the lines
   again and drops these changes.
6. Choose **Excel (XLSX)** or **CSV** and **Export**. Values, mass and units
   are rounded to whole units (a mass under 1 kg counts as 1); Greece is
   written EL. The file is kept in the chatter.
7. **Mark as Done** once filed: the lines are locked until Reset to Draft.
