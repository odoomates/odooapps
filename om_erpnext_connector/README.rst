=========================================
 ERPNext Connector - Import from ERPNext
=========================================

The starting point of the ERPNext Connector of Odoo Mates. It will move a
ERPNext company into Odoo: chart of accounts, customers, suppliers, taxes,
opening balances, open invoices, history, items, warehouses, batches, serial
numbers, checked against ERPNext before anything is posted. It has no code, menu
or data yet.

It depends only on ``mail`` today. It will depend on the shared connector base
(``om_account_connector_base``) once that module is available.

This module is in beta. The parts listed below are **planned and not available
yet**: they will be added one by one, in the order users ask for them.

How ERPNext data will be read
==============================

* **REST API with token**: Every document type is readable through the REST API
  with an API key and secret of a read-only user, with filters, fields and
  paging.
* **Companies**: Each ERPNext company becomes an Odoo company; cost centres
  become analytic accounts.
* **Source reports**: Trial balance, accounts receivable and payable reports of
  ERPNext give the figures the import is checked against.

Planned (not available yet)
===========================

* **om_erpnext_base** - ERPNext Connector Base (phase 1): Connection to ERPNext
  (read only: nothing is changed there), reading into staging tables in the
  background with resume; counts per object and year, data volume and a
  recommended strategy before anything is imported.
* **om_erpnext_account** - ERPNext Connector Accounting (phase 1): Chart of
  accounts, customers and vendors, taxes, journals, opening balances, open
  invoices and bills, history by date window with payments kept linked, and the
  check against the trial balance. Payment entries keep their references to
  invoices; journal entries keep their voucher numbers.
* **om_erpnext_stock** - ERPNext Connector Inventory (phase 2): Items, units,
  warehouse tree as Odoo locations, batches, serial numbers and the opening
  stock from the stock ledger at the valuation of ERPNext.
* **om_erpnext_sync** - ERPNext Connector Sync (phase 3): One-way sync of
  customers, items, invoices and payments from ERPNext, by modification time or
  webhooks.

Still to confirm
================

* Reading the trial balance and ageing reports through the API: to confirm for
  each ERPNext version (13 to 15 and later).
* Custom fields and custom document types: kept in the raw data, mapped on
  request.

Tell us what you need
=====================

What do you need to move first, and how much history? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample data with names changed helps a lot.

Trademarks
==========

ERPNext is a trademark of its owner. Odoo Mates is not affiliated with, endorsed
or supported by them; the name is used only to say which data the app reads.

Installation
============

Install **ERPNext Connector - Import from ERPNext** from the Apps menu
(technical name ``om_erpnext_connector``). It adds no menu yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
