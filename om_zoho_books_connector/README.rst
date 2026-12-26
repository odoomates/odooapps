===============================================
 Zoho Books Connector - Import from Zoho Books
===============================================

The starting point of the Zoho Books Connector of Odoo Mates. It will move a
Zoho Books company into Odoo: chart of accounts, contacts, GST and VAT taxes,
opening balances, open invoices and bills, history, items, checked against Zoho
Books before anything is posted. It has no code, menu or data yet.

It depends only on ``mail`` today. It will depend on the shared connector base
(``om_account_connector_base``) once that module is available.

This module is in beta. The parts listed below are **planned and not available
yet**: they will be added one by one, in the order users ask for them.

How Zoho Books data will be read
=================================

* **REST API with OAuth**: Chart of accounts, contacts, items, invoices, bills,
  credit notes, customer and vendor payments, journals, bank accounts and taxes
  of one organization.
* **Regional data centres**: Each account lives in one data centre (for example
  .com, .eu, .in, .com.au, .sa): the connection asks for the region.
* **Request limits**: About 100 requests per minute per organization, with a
  daily limit by plan: reading is paced and resumes the next day when needed.
* **GST and VAT details**: Tax registration numbers, place of supply and tax
  treatment kept on partners and documents.

Planned (not available yet)
===========================

* **om_zoho_books_base** - Zoho Books Connector Base (phase 1): Connection to
  Zoho Books (read only: nothing is changed there), reading into staging tables
  in the background with resume; counts per object and year, data volume and a
  recommended strategy before anything is imported.
* **om_zoho_books_account** - Zoho Books Connector Accounting (phase 1): Chart
  of accounts, customers and vendors, taxes, journals, opening balances, open
  invoices and bills, history by date window with payments kept linked, and the
  check against the trial balance. Payments keep the invoices and bills they
  settle; tax treatment and place of supply map to Odoo fiscal positions.
* **om_zoho_books_stock** - Zoho Books Connector Inventory (phase 2): Items with
  opening stock and value; warehouses or locations where the organization uses
  them.
* **om_zoho_books_sync** - Zoho Books Connector Sync (phase 3): One-way sync of
  contacts, items, invoices and payments from Zoho Books, by modification time
  (webhooks where the plan offers them).

Still to confirm
================

* Opening balances: whether the API returns them as such or they are rebuilt
  from a trial balance on the cut-over date; to confirm in the API reference.
* Daily request limits per plan: not stated on the page we read; large histories
  may need several days of reading on small plans.
* Warehouses / locations and batch tracking: available depending on edition and
  on Zoho Inventory; to confirm per organization.
* Trial balance and ageing through the API: to confirm; otherwise checked
  against exported reports.

Tell us what you need
=====================

What do you need to move first, and how much history? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample data with names changed helps a lot.

Trademarks
==========

Zoho Books is a trademark of its owner. Odoo Mates is not affiliated with,
endorsed or supported by them; the name is used only to say which data the app
reads.

Installation
============

Install **Zoho Books Connector - Import from Zoho Books** from the Apps menu
(technical name ``om_zoho_books_connector``). It adds no menu yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
