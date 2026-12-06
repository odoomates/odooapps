===========
Tax Returns
===========

A register of the tax returns of each company on Odoo 20 Community Edition,
read from the tax report of the localization (VAT, GST, sales tax).

Features
========

* **Periods**: monthly, quarterly or yearly, from the month a period starts
  in; the due date of each return; one return per period and tax report.
* **Boxes** read from the Community tax report of the country, with the
  journal items behind each box.
* **Adjustments** with their reason, and **figures changed by hand**: both stay
  when the return is computed again, and the totals of the report follow them.
* **Checks** before filing: drafts dated in the period, credit notes without
  the invoice they correct, taxes that reach no box, a missing tax ID, entries
  posted in a filed period. A check can be marked as reviewed; it stays
  reviewed when the checks run again.
* **Filing**: draft and filed, with the reference and the date given by the tax
  authority; a filed return is locked. The Tax Closing then sets the tax lock
  date of the period.
* **Working papers**: an Excel file with the boxes, the transactions of each
  box, the adjustments and the checks, and a PDF.

Country modules
===============

A country module builds its own return on ``om.tax.return.mixin`` and the line,
adjustment and check mixins, or extends ``om.tax.return``: its report, its
boxes, its checks (``_om_check_values``), its due date (``_om_due_date``) and
its adjustment reasons.

Configuration
=============

Accounting, Configuration, Settings, block **Tax Returns**: the length of the
tax periods and the month a period starts in.

Usage
=====

Accounting, Reporting, Tax Returns.

Credits
=======

Odoo Mates, odoomates@gmail.com
