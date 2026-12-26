===================================
 Busy Connector - Import from Busy
===================================

The starting point of the Busy Connector of Odoo Mates. It will move a Busy
company into Odoo: accounts, parties, GST, opening balances, open bills,
vouchers, items, material centres, opening stock, checked against Busy before
anything is posted. It has no code, menu or data yet.

It depends only on ``mail`` today. It will depend on the shared connector base
(``om_account_connector_base``) once that module is available.

This module is in beta. The parts listed below are **planned and not available
yet**: they will be added one by one, in the order users ask for them.

How Busy data will be read
===========================

* **Export files first**: Busy exports masters and vouchers to Excel and XML
  (Administration > Data Export / Import); the import reads these files.
* **Masters, then vouchers**: Account groups, ledgers, parties with GSTIN,
  items, units and material centres first, then the vouchers.
* **Shared desktop agent later**: The same Windows agent planned for Tally and
  the other desktop tools will read Busy on the customer computer.

Planned (not available yet)
===========================

* **om_busy_base** - Busy Connector Base (phase 1): Reads the export files of
  Busy into staging tables; counts per object and year, data volume and a
  recommended strategy before anything is imported.
* **om_busy_account** - Busy Connector Accounting (phase 1): Chart of accounts,
  customers and vendors, taxes, journals, opening balances, open invoices and
  bills, history by date window with payments kept linked, and the check against
  the trial balance. Parties matched by GSTIN first; bill-by-bill references
  become open invoices and bills.
* **om_busy_stock** - Busy Connector Inventory (phase 2): Items, units, material
  centres as Odoo locations, batches where used, opening stock at the value of
  Busy.

Still to confirm
================

* No public API found: reading is through export files, and later the desktop
  agent.
* XML export is not available in the Basic edition: Excel files are read there.
* The exact columns of the Excel and XML exports differ between releases: to
  settle on real files.

Tell us what you need
=====================

What do you need to move first, and how much history? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample data with names changed helps a lot.

Trademarks
==========

Busy is a trademark of its owner. Odoo Mates is not affiliated with, endorsed or
supported by them; the name is used only to say which data the app reads.

Installation
============

Install **Busy Connector - Import from Busy** from the Apps menu (technical name
``om_busy_connector``). It adds no menu yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
