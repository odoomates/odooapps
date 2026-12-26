===========================================
 NetSuite Connector - Import from NetSuite
===========================================

The starting point of the NetSuite Connector of Odoo Mates. It will move a
NetSuite company into Odoo: subsidiaries, chart of accounts, customers, vendors,
tax codes, opening balances, open invoices, history, items, locations, checked
against NetSuite before anything is posted. It has no code, menu or data yet.

It depends only on ``mail`` today. It will depend on the shared connector base
(``om_account_connector_base``) once that module is available.

This module is in beta. The parts listed below are **planned and not available
yet**: they will be added one by one, in the order users ask for them.

How NetSuite data will be read
===============================

* **SuiteTalk REST with OAuth 2.0**: Record service and SuiteQL queries over
  REST, with an OAuth 2.0 integration and a read-only role.
* **SuiteQL extraction**: Paged queries (up to 1,000 rows a page) split by date
  or ID range to stay inside the result limits.
* **Subsidiaries and segments**: Subsidiaries become Odoo companies; classes,
  departments and locations become analytic plans.

Planned (not available yet)
===========================

* **om_netsuite_base** - NetSuite Connector Base (phase 1): Connection to
  NetSuite (read only: nothing is changed there), reading into staging tables in
  the background with resume; counts per object and year, data volume and a
  recommended strategy before anything is imported.
* **om_netsuite_account** - NetSuite Connector Accounting (phase 1): Chart of
  accounts, customers and vendors, taxes, journals, opening balances, open
  invoices and bills, history by date window with payments kept linked, and the
  check against the trial balance. Payments keep the invoices they apply to;
  custom fields and custom records kept in the raw data, mapped on request.
* **om_netsuite_stock** - NetSuite Connector Inventory (phase 2): Items, units,
  locations as Odoo warehouses, lots and serial numbers where enabled, opening
  stock.
* **om_netsuite_sync** - NetSuite Connector Sync (phase 3): One-way sync later,
  by last modified date.

Still to confirm
================

* Maximum rows per SuiteQL query (reported as 100,000): to confirm in the Oracle
  documentation; extraction is split by ranges in any case.
* Enabled features (OneWorld, multi-currency, multi-location inventory) differ
  per account: checked at discovery.
* Testing needs a NetSuite sandbox or developer account.

Tell us what you need
=====================

What do you need to move first, and how much history? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample data with names changed helps a lot.

Trademarks
==========

NetSuite is a trademark of its owner. Odoo Mates is not affiliated with,
endorsed or supported by them; the name is used only to say which data the app
reads.

Installation
============

Install **NetSuite Connector - Import from NetSuite** from the Apps menu
(technical name ``om_netsuite_connector``). It adds no menu yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
