===============================================
 QuickBooks Connector - Import from QuickBooks
===============================================

The starting point of the QuickBooks Connector of Odoo Mates. It will move a
QuickBooks company into Odoo: chart of accounts, customers, vendors, taxes,
opening balances, open invoices and bills, history, items, checked against
QuickBooks before anything is posted. It has no code, menu or data yet.

It depends only on ``mail`` today. It will depend on the shared connector base
(``om_account_connector_base``) once that module is available.

This module is in beta. The parts listed below are **planned and not available
yet**: they will be added one by one, in the order users ask for them.

How QuickBooks data will be read
=================================

* **QuickBooks Online**: Accounting API with OAuth 2.0 sign-in: accounts,
  customers, vendors, items, invoices, sales receipts, bills, payments, credit
  memos, deposits and journal entries.
* **Paging and changes**: Query endpoint with paged results; change data capture
  returns what changed in the last 30 days, which suits a final delta before
  go-live.
* **Source reports**: The trial balance and ageing reports of the API give the
  figures the import is checked against.
* **QuickBooks Desktop**: Lists and reports exported to files first; later the
  shared Windows agent reads the company file through the Web Connector and
  qbXML.

Planned (not available yet)
===========================

* **om_quickbooks_base** - QuickBooks Connector Base (phase 1): Connection to
  QuickBooks (read only: nothing is changed there), reading into staging tables
  in the background with resume; counts per object and year, data volume and a
  recommended strategy before anything is imported.
* **om_quickbooks_account** - QuickBooks Connector Accounting (phase 1): Chart
  of accounts, customers and vendors, taxes, journals, opening balances, open
  invoices and bills, history by date window with payments kept linked, and the
  check against the trial balance. Sales receipts are kept apart from invoices;
  payments keep the invoices they settle; deposits keep their payments; classes
  and locations become analytic accounts.
* **om_quickbooks_stock** - QuickBooks Connector Inventory (phase 2): Inventory
  items with quantity on hand and value; QuickBooks Online keeps one stock
  figure per item, so all stock goes to one Odoo location.
* **om_quickbooks_desktop** - QuickBooks Desktop (phase 3): Export files of
  QuickBooks Desktop first (lists, trial balance, open items), then reading
  through the shared Windows agent with the Web Connector and qbXML.
* **om_quickbooks_sync** - QuickBooks Connector Sync (phase 3): One-way sync of
  customers, vendors, items, invoices and payments from QuickBooks Online, using
  change data capture and webhooks.

Still to confirm
================

* Request limits per company and per minute: to confirm against the current
  Intuit developer pages.
* Multi-location inventory: the Online API documents departments (locations) for
  tracking but no per-site stock; per-site stock is documented for Desktop
  Enterprise only.
* Lots and serial numbers: not found in the Online API; stock is imported
  without lots.
* Desktop: which export files give a complete trial balance and open items
  depends on the edition and year; to settle on real files.

Tell us what you need
=====================

What do you need to move first, and how much history? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample data with names changed helps a lot.

Trademarks
==========

QuickBooks is a trademark of its owner. Odoo Mates is not affiliated with,
endorsed or supported by them; the name is used only to say which data the app
reads.

Installation
============

Install **QuickBooks Connector - Import from QuickBooks** from the Apps menu
(technical name ``om_quickbooks_connector``). It adds no menu yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
