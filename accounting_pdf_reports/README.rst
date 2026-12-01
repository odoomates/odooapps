====================================
Odoo 18 Accounting Financial Reports
====================================

This Module will provide all the financial reports for odoo 18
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
* Print the taxes withheld on payments (Community's
  ``l10n_account_withholding_tax``) in a Withholding section of their own,
  their base counted once.
* Print the Tax Report By Tax Grid: the tax return of your country as its
  fiscal localization lays it out, grid by grid, with its totals, ready to
  copy into the tax office's portal. Some 95 localizations ship one, among
  them Belgium, France, Germany, the Netherlands, Spain, the United Kingdom,
  India, Saudi Arabia, the United Arab Emirates, Mexico and Australia.
* Close a tax period: a draft entry that clears the tax accounts of the period
  against a tax payable or receivable account. The closing sets the tax lock
  date of the company to the end of the period, so the taxes of a closed period
  cannot change and the period cannot be closed twice. To reopen it, reverse the
  closing entry and move the tax lock date back in the lock dates.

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

Several companies
=================

The Balance Sheet, the Profit and Loss, the Trial Balance, the General Ledger,
the Partner Ledger, the Aged Partner Balance, the Cash Flow and the Annual
Report cover the companies selected in the company switcher, with the branches
they consolidate. The wizards offer the journals of all of them.

The report is in the currency of the active company. The amounts of a company
in another currency are converted with the rates of Accounting > Configuration >
Currencies, for the dates of the report:

* the balances at the rate of the end date;
* the income and the expenses month by month at the average rate of each month;
* the difference this makes in the Balance Sheet is the **Currency translation
  adjustment**, a line of the equity, and in the Cash Flow the **Effect of
  exchange rate changes on cash**, so that both still add up.

The header of the PDF then says which companies, which currency and which
rates. With one company and its branches, nothing changes.

With several companies selected, the Tax Report asks which ones: all the
selected companies, their taxes added up and converted like the income, or the
active company only, as its tax return. A tax return is filed per company, and
the wizard warns about it. The tax return by tax grid, the Tax Closing and the
Journals Audit stay per company; their wizard says so.

Custom financial reports
========================

Beside the Balance Sheet and the Profit and Loss, build reports of your own (a
management P&L, operating expenses, a gross margin) and open each one from a
menu of its own:

1. In Configuration > Accounting > Financial Reports, create a report and add
   its sections: accounts, account types, the value of another report, or the
   sum of the sections below. Each section has its sign and its level of
   detail.
2. On the form of the report, click **Add to Menu** and pick the menu name, the
   parent menu and the position among its menus.
3. Open the new menu: the report wizard opens with the report chosen. Set the
   dates, a comparison if you need one, and print. With Dynamic Accounting
   Reports (``om_dynamic_reports``) installed, the same menu opens the report on
   screen.

**Remove Menu** takes the menu away again, and deleting the report removes its
menu too. The accounting managers add the menus; the menu shows for the users
who see the statement reports.


Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>


Author & Maintainer
-------------------

This module is maintained by the Odoo Mates