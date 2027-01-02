===========================================================
 SAP Business One Connector - Import from SAP Business One
===========================================================

The starting point of the SAP Business One Connector of Odoo Mates. It will move
a SAP Business One company into Odoo: chart of accounts, business partners, tax
codes, opening balances, open invoices, history, items, warehouses, batches,
serial numbers, checked against SAP Business One before anything is posted. It
has no code, menu or data yet.

It depends only on ``mail`` today. It will depend on the shared connector base
(``om_account_connector_base``) once that module is available.

This module is in beta. The parts listed below are **planned and not available
yet**: they will be added one by one, in the order users ask for them.

How SAP Business One data will be read
=======================================

* **Service Layer**: The REST (OData) Service Layer with a session login per
  company database: chart of accounts, business partners, items, warehouses,
  documents, payments and journal entries.
* **HANA and SQL Server**: Service Layer runs on SAP HANA, and on Microsoft SQL
  Server from version 10.0.
* **Batches and serials**: Batch and serial number details read with the items.

Planned (not available yet)
===========================

* **om_sap_b1_base** - SAP Business One Connector Base (phase 1): Connection to
  SAP Business One (read only: nothing is changed there), reading into staging
  tables in the background with resume; counts per object and year, data volume
  and a recommended strategy before anything is imported.
* **om_sap_b1_account** - SAP Business One Connector Accounting (phase 1): Chart
  of accounts, customers and vendors, taxes, journals, opening balances, open
  invoices and bills, history by date window with payments kept linked, and the
  check against the trial balance. Incoming and outgoing payments keep the
  invoices they settle; document numbers kept as references.
* **om_sap_b1_stock** - SAP Business One Connector Inventory (phase 2): Items,
  units of measure groups, warehouses as Odoo locations, batches, serial numbers
  and opening stock.
* **om_sap_b1_sync** - SAP Business One Connector Sync (phase 3): One-way sync
  later, by update date; to decide with pilot users.

Still to confirm
================

* Older releases on SQL Server without Service Layer: would need export files
  instead.
* Localization add-ons and user-defined fields: kept in the raw data, mapped per
  customer.
* There is no public free sandbox: testing needs a partner or customer
  landscape.

Tell us what you need
=====================

What do you need to move first, and how much history? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample data with names changed helps a lot.

Trademarks
==========

SAP Business One is a trademark of its owner. Odoo Mates is not affiliated with,
endorsed or supported by them; the name is used only to say which data the app
reads.

Installation
============

Install **SAP Business One Connector - Import from SAP Business One** from the
Apps menu (technical name ``om_sap_b1_connector``). It adds no menu yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
