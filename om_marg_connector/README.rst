===================================
 Marg Connector - Import from Marg
===================================

The starting point of the Marg Connector of Odoo Mates. It will move a Marg
company into Odoo: ledgers, parties, GST, opening balances, outstanding bills,
vouchers, products, batches with expiry, opening stock, checked against Marg
before anything is posted. It has no code, menu or data yet.

It depends only on ``mail`` today. It will depend on the shared connector base
(``om_account_connector_base``) once that module is available.

This module is in beta. The parts listed below are **planned and not available
yet**: they will be added one by one, in the order users ask for them.

How Marg data will be read
===========================

* **Export files first**: Marg exports ledgers, products and vouchers through
  its data import / export utilities; the import reads these files.
* **Batches and expiry**: Pharma and retail companies keep stock by batch with
  expiry and MRP: kept as Odoo lots with expiry dates.
* **Shared desktop agent later**: The same Windows agent planned for Tally and
  the other desktop tools will read Marg on the customer computer.

Planned (not available yet)
===========================

* **om_marg_base** - Marg Connector Base (phase 1): Reads the export files of
  Marg into staging tables; counts per object and year, data volume and a
  recommended strategy before anything is imported.
* **om_marg_account** - Marg Connector Accounting (phase 1): Chart of accounts,
  customers and vendors, taxes, journals, opening balances, open invoices and
  bills, history by date window with payments kept linked, and the check against
  the trial balance. Parties matched by GSTIN first; outstanding bills become
  open invoices and bills.
* **om_marg_stock** - Marg Connector Inventory (phase 2): Products, units,
  stores as Odoo locations, batches with expiry date, opening stock at the value
  of Marg.

Still to confirm
================

* No public API documentation found: reading is through export files, and later
  the desktop agent.
* Export layouts (Excel, the export made for Tally) differ by release and setup:
  to settle on real files.
* MRP and scheme discounts: how they are kept in Odoo to be decided with users.

Tell us what you need
=====================

What do you need to move first, and how much history? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample data with names changed helps a lot.

Trademarks
==========

Marg is a trademark of its owner. Odoo Mates is not affiliated with, endorsed or
supported by them; the name is used only to say which data the app reads.

Installation
============

Install **Marg Connector - Import from Marg** from the Apps menu (technical name
``om_marg_connector``). It adds no menu yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
