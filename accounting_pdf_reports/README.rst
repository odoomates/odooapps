====================================
Odoo 17 Accounting Financial Reports
====================================

This Module will provide all the financial reports for odoo 17
community edition

Financial Reports
=================

* The Balance Sheet is always computed at its end date (As of): the wizard
  asks for no start date, and so do the Balance Sheet pages and the total assets
  of the Annual Report.
* A payment of a customer or a supplier follows the invoices and bills it pays
  in the Cash Flow Statement: the part paid for an asset, a loan or equity goes
  to the investing or financing activities, the rest stays operating.

Tax Report
==========

* Print a Tax Report for a period picked from shortcuts (this or last month,
  quarter or fiscal year) or for any custom date range.
* Count a cash basis tax in the period of the payment, not of the invoice.
* Print the Tax Report By Tax Grid: the tax return of your country as its
  fiscal localization lays it out, grid by grid, with its totals, ready to
  copy into the tax office's portal.
* Close a tax period: a draft entry that clears the tax accounts of the period
  against a tax payable or receivable account.

Installation
============

To install this module, you need to:

Download the module and add it to your Odoo addons folder. Afterward, log on to
your Odoo server and go to the Apps menu. Trigger the debug mode and update the
list by clicking on the "Update Apps List" link. Now install the module by
clicking on the install button.

Upgrade
============

To upgrade this module, you need to:

Download the module and add it to your Odoo addons folder. Restart the server
and log on to your Odoo server. Select the Apps menu and upgrade the module by
clicking on the upgrade button.

The Profit and Loss shows the expenses as positive amounts, subtracted from the
income, and the Aged Payable shows what is owed to the suppliers as positive
amounts. Only the display changes: no entry, total or result changes. The
upgrade sets the sign of the standard Expense line of the Profit and Loss;
financial reports of your own keep theirs.


Configuration
=============

There is Nothing to Configure


Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>


Author & Maintainer
-------------------

This module is maintained by the Odoo Mates