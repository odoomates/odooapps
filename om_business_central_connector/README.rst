========================================================================
 Business Central Connector - Import from Dynamics 365 Business Central
========================================================================

The starting point of the Business Central Connector of Odoo Mates. It will move
a Dynamics 365 Business Central company into Odoo: companies, chart of accounts,
dimensions, customers, vendors, opening balances, open invoices, history, items,
locations, checked against Business Central before anything is posted. It has no
code, menu or data yet.

It depends only on ``mail`` today. It will depend on the shared connector base
(``om_account_connector_base``) once that module is available.

This module is in beta. The parts listed below are **planned and not available
yet**: they will be added one by one, in the order users ask for them.

How Business Central data will be read
=======================================

* **REST API v2.0**: Standard API pages with a Microsoft Entra ID (OAuth) app:
  companies, accounts, customers, vendors, items, sales and purchase invoices,
  payments and general ledger entries.
* **Dimensions**: Dimensions and dimension values become Odoo analytic plans and
  accounts.
* **Companies**: Each company of the environment becomes an Odoo company.

Planned (not available yet)
===========================

* **om_business_central_base** - Business Central Connector Base (phase 1):
  Connection to Business Central (read only: nothing is changed there), reading
  into staging tables in the background with resume; counts per object and year,
  data volume and a recommended strategy before anything is imported.
* **om_business_central_account** - Business Central Connector Accounting (phase
  1): Chart of accounts, customers and vendors, taxes, journals, opening
  balances, open invoices and bills, history by date window with payments kept
  linked, and the check against the trial balance. Applied entries keep payments
  linked to invoices; posted document numbers kept as references.
* **om_business_central_stock** - Business Central Connector Inventory (phase
  2): Items, units, locations as Odoo warehouses, opening stock from the item
  ledger entries.
* **om_business_central_sync** - Business Central Connector Sync (phase 3):
  One-way sync from Business Central with webhook subscriptions and modification
  dates.

Still to confirm
================

* Report pages (trial balance, aged receivables / payables) in API v2.0: to
  confirm in the API reference.
* Lot and serial numbers: not checked in the standard API pages; may need a
  custom API page.
* Fields of extensions are not in the standard API: custom API pages per
  customer.

Tell us what you need
=====================

What do you need to move first, and how much history? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample data with names changed helps a lot.

Trademarks
==========

Dynamics 365 Business Central is a trademark of its owner. Odoo Mates is not
affiliated with, endorsed or supported by them; the name is used only to say
which data the app reads.

Installation
============

Install **Business Central Connector - Import from Dynamics 365 Business
Central** from the Apps menu (technical name ``om_business_central_connector``).
It adds no menu yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
