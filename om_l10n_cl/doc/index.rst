====================
 Chile - Accounting
====================

What it does
============

Installs the Chilean localization of Odoo Community (``l10n_cl``), Odoo Mates Accounting (``om_account_accountant``)
and the Chilean modules of Odoo Mates. It has no code, menu or data of its own.

Built
=====

* Honorarios Withholding (``om_l10n_cl_honorarios``): Accounting > Honorarios.
* F29 Monthly Records (``om_l10n_cl_f29``): Accounting > F29.
* Purchase and Sales Register (RCV) (``om_l10n_cl_rcv``): Accounting > RCV.
* Financial Statements (``om_l10n_cl_reports``): Accounting > Reporting > Chile, and the IFRS statements.
* Tax Depreciation (``om_l10n_cl_asset``): Accounting > Reporting > Tax Depreciation (Chile).
* Bank Statement Import (``om_l10n_cl_bank_statement``): the Banco BICE cartola and the statements of other Chilean
  banks in the bank statement import of the bank journals.

Each module has its own user guide in its ``doc`` folder.

Planned
=======

* Bank statements of Banco de Chile, BancoEstado, Santander and BCI: waiting for sample statements (Banco BICE is
  built).
* SII electronic documents (DTE): planned here. For now, they are available in the OCA project OCA/l10n-chile
  (https://github.com/OCA/l10n-chile).

Setup
=====

#. Install the module on a database with a company on the Chilean chart of accounts.
#. Settings > Accounting > Tax Returns: set the PPM rate of the company.
#. Enter the UTM values (Accounting > F29 > UTM Values) and the update factors of the SII (Accounting > Honorarios >
   Update Factors).
#. Set the SII useful life and the tax method on the asset categories.
#. Set the bank account number on each bank journal, to import its statements.

Feedback
========

Tell us what you need next: comment on the pull request on GitHub or write to odoomates@gmail.com.
