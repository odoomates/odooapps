====================
 Kenya - Accounting
====================

What it does
============

Installs the Kenyan modules of Odoo Mates and Odoo Mates Accounting
(``om_account_accountant``) on top of the Kenyan localization of Odoo Community
(``l10n_ke``). It has no code, menu or data of its own.

Modules
=======

* Bank and M-Pesa Statements (``om_l10n_ke_bank_statement``)
* VAT3 Return Sheets (``om_l10n_ke_vat``)
* Income Tax Withholding (``om_l10n_ke_wht``)
* IFRS Financial Statements (``om_l10n_ke_reports``)
* Capital Allowances (``om_l10n_ke_asset``)

Each module has its own guide in its ``doc`` folder.

Setup
=====

#. Install the module on a database with a company on the Kenyan chart of
   accounts.
#. Put the Paybill or Till number as the account number of the M-Pesa journal
   and the account numbers on the bank journals.
#. Give the company its KRA PIN, and the partners theirs.
#. Give each asset category its capital allowance class.

Feedback
========

Send us a statement that is not read, or tell us what is missing: comment on
the pull request on GitHub or write to odoomates@gmail.com.
