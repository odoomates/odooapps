===================================
 Sage Connector - Import from Sage
===================================

The starting point of the Sage Connector of Odoo Mates. It will move a Sage
company into Odoo: ledger accounts, contacts, tax rates, opening balances, open
invoices, history, products, checked against Sage before anything is posted. It
has no code, menu or data yet.

It depends only on ``mail`` today. It will depend on the shared connector base
(``om_account_connector_base``) once that module is available.

This module is in beta. The parts listed below are **planned and not available
yet**: they will be added one by one, in the order users ask for them.

How Sage data will be read
===========================

* **Sage Accounting (cloud)**: Accounting API v3.1 with OAuth 2.0: ledger
  accounts, contacts, products, sales and purchase invoices, payments, journals
  and tax rates.
* **Opening balances**: The cloud API has ledger, contact and bank opening
  balances, read as such.
* **Sage 50 (desktop)**: Exported files (CSV / Excel of lists, trial balance and
  open items) first; the shared Windows agent later.

Planned (not available yet)
===========================

* **om_sage_base** - Sage Connector Base (phase 1): Connection to Sage (read
  only: nothing is changed there), reading into staging tables in the background
  with resume; counts per object and year, data volume and a recommended
  strategy before anything is imported.
* **om_sage_account** - Sage Connector Accounting (phase 1): Chart of accounts,
  customers and vendors, taxes, journals, opening balances, open invoices and
  bills, history by date window with payments kept linked, and the check against
  the trial balance. Contact payments keep the invoices they settle; tax rates
  mapped per country (UK, Ireland, Canada and others).
* **om_sage_stock** - Sage Connector Inventory (phase 2): Stock items with
  quantity and cost where the edition tracks them; one Odoo location.
* **om_sage_sync** - Sage Connector Sync (phase 3): One-way sync of contacts,
  products, invoices and payments from Sage Accounting (cloud), by modification
  date.

Still to confirm
================

* Sage 50 differs by country (UK/Ireland, US, Canada are separate products):
  which one first depends on requests.
* API features differ by plan and country (Accounting Standard / Plus); to
  confirm per region.
* Stock items through the cloud API: to confirm the fields available.

Tell us what you need
=====================

What do you need to move first, and how much history? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample data with names changed helps a lot.

Trademarks
==========

Sage is a trademark of its owner. Odoo Mates is not affiliated with, endorsed or
supported by them; the name is used only to say which data the app reads.

Installation
============

Install **Sage Connector - Import from Sage** from the Apps menu (technical name
``om_sage_connector``). It adds no menu yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
