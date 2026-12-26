===================================
 Xero Connector - Import from Xero
===================================

The starting point of the Xero Connector of Odoo Mates. It will move a Xero
company into Odoo: chart of accounts, contacts, tax rates, tracking categories,
opening balances, open invoices and bills, history, items, checked against Xero
before anything is posted. It has no code, menu or data yet.

It depends only on ``mail`` today. It will depend on the shared connector base
(``om_account_connector_base``) once that module is available.

This module is in beta. The parts listed below are **planned and not available
yet**: they will be added one by one, in the order users ask for them.

How Xero data will be read
===========================

* **Accounting API with OAuth 2.0**: Accounts, contacts, items, invoices and
  bills, credit notes, payments, bank transactions, manual journals and tax
  rates of one organization.
* **Tracking categories**: Up to two tracking categories per organization,
  mapped to Odoo analytic plans.
* **Source reports**: Trial balance and aged receivables / payables reports give
  the figures the import is checked against.
* **Request limits**: Per-minute and per-day limits per organization: reading is
  paced and resumes where it stopped.

Planned (not available yet)
===========================

* **om_xero_base** - Xero Connector Base (phase 1): Connection to Xero (read
  only: nothing is changed there), reading into staging tables in the background
  with resume; counts per object and year, data volume and a recommended
  strategy before anything is imported.
* **om_xero_account** - Xero Connector Accounting (phase 1): Chart of accounts,
  customers and vendors, taxes, journals, opening balances, open invoices and
  bills, history by date window with payments kept linked, and the check against
  the trial balance. Payments and allocations keep the invoices they settle;
  tracking categories become analytic accounts; bank transactions without an
  invoice are posted as bank entries.
* **om_xero_stock** - Xero Connector Inventory (phase 2): Tracked items with
  quantity on hand and value; Xero has no warehouses or lots, so stock goes to
  one Odoo location.
* **om_xero_sync** - Xero Connector Sync (phase 3): One-way sync of contacts,
  items, invoices and payments from Xero, using modified-since reads and
  webhooks.

Still to confirm
================

* Conversion (opening) balances: not found as an API object; the opening entry
  is rebuilt from the trial balance report on the cut-over date.
* Exact request limits and page sizes: to confirm against the current Xero
  developer pages.
* Inventory: tracked items only, no warehouses, lots or serial numbers.

Tell us what you need
=====================

What do you need to move first, and how much history? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample data with names changed helps a lot.

Trademarks
==========

Xero is a trademark of its owner. Odoo Mates is not affiliated with, endorsed or
supported by them; the name is used only to say which data the app reads.

Installation
============

Install **Xero Connector - Import from Xero** from the Apps menu (technical name
``om_xero_connector``). It adds no menu yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
