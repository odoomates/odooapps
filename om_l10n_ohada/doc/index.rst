====================
 OHADA - Accounting
====================


What it does
============

Installs the OHADA localization of Odoo Community (``l10n_syscohada``), Odoo Mates
Accounting (``om_account_accountant``) and the SYSCOHADA financial statements
(``om_l10n_ohada_reports``, beta). It has no code, menu or data of its own.

Available modules
=================

* SYSCOHADA Financial Statements (``om_l10n_ohada_reports``, beta): Bilan,
  Compte de résultat, cash flow statement (TFT) and the first notes, in
  Accounting > Reporting > OHADA.

Planned modules
===============

Not available yet; they come in this order of phases, adjusted to what users ask
for:

* Phase 1: VAT Return (``om_l10n_ohada_vat``)
* Phase 2: Withholding Taxes (``om_l10n_ohada_wht``)
* Phase 2: Bank Statement Import (``om_l10n_ohada_bank_statement``)
* Phase 3: Cheque Printing (``om_l10n_ohada_check_printing``)
* Phase 3: DSF Workbook (``om_l10n_ohada_dsf``)
* Phase 3: Tax Depreciation (``om_l10n_ohada_asset``)
* Phase 3: SYSCEBNL Statements (``om_l10n_ohada_syscebnl``)

Setup
=====

#. Install the module on a database with a company on the OHADA chart of
   accounts.
#. Check the taxes and the tax report of the Community localization.
#. Open the SYSCOHADA statements in Accounting > Reporting > OHADA and map
   the accounts with codes of your own in Accounting > Configuration > OHADA.
#. Use the Accounting app of Odoo Mates for reports, assets, budgets and bank
   reconciliation.

Feedback
========

Tell us which planned module you need first, and how the statements fit your
books: comment on the pull request on
GitHub or write to odoomates@gmail.com.
