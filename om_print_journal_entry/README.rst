=====================
Print Journal Entries
=====================

Print any journal entry, invoice or bill as a PDF.

Open a journal entry, an invoice, a bill or a payment entry and click
**Print > Journal Entries** (in the action menu from Odoo 17), or select several
entries in the list and print them together. The PDF, on the company letterhead, shows:

* what the entry is (journal entry, customer invoice, vendor bill...), its
  number and a status badge;
* the journal, accounting date, invoice and due dates, partner, reference and
  source document;
* every line: account, partner, label, analytic distribution, taxes, debit and
  credit, and the amount in currency for an entry in another currency;
* the totals of debit and credit;
* a tax summary: the base and the amount of each tax.

Columns that would be empty are left out.

Installation
============

The module holds no Python code: install it as any module, or import it as a zip
file from Apps > Import Module (developer mode), without access to the server.

In a folder of your own modules, keep it next to at least one module with Python code: Odoo 20 skips an
addons folder that holds none. If it is your only module, import the zip file instead.

This print used to be part of Accounting PDF Reports (``accounting_pdf_reports``):
on a database where that module still has it, the report is handed over.

Updating from an older version
==============================

The print looks the same. Only a copy of the report you made yourself needs a
change: the ``om_print_...`` methods it may call are gone, and their values are
now worked out in the template. Copy the lines from the new template.

Credits
=======

Odoo Mates, odoomates@gmail.com
