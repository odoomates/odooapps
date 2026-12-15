===================
Hungary - Intrastat
===================

The monthly Intrastat questionnaires of the Hungarian Central Statistical Office
(KSH): 2010 dispatches and 2012 arrivals, from the posted invoices and bills, with
the CSV file KSH-Elektra imports. Built on the Intrastat Reports module of Odoo
Mates. This module is in beta.

Features
========

* **Items added up** by commodity code, nature of transaction, partner country,
  country of origin and VAT number, as KSH asks.
* **Net mass or supplementary units**: three decimals below one, whole above.
* **Statistical value** only for the flows above the threshold of the year, or after
  processing under contract (natures 51 and 52).
* **Missing data listed** before the export.
* **KSH-Elektra CSV** of 2026 with the contacts of the questionnaire.
* The due date: 15th of the next month or the next working day.

Not included
============

Nothing is sent to KSH. Whether the company has to declare is not worked out: in
2026 the thresholds are 500 million HUF of arrivals and 200 million HUF of
dispatches. The optional grouping of small consignments (code 99500000) and the
movements without an invoice are not included: add lines by hand.

Credits
=======

Odoo Mates, odoomates@gmail.com
