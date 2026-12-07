=======================
Pakistan - Accounting
=======================

What it does
============

Installs all the Pakistani accounting modules of Odoo Mates at once:

* Pakistan - Sales Tax Return (FBR)
* Pakistan - Income Tax Withholding
* Pakistan - IFRS Financial Statements
* Pakistan - Tax Depreciation (Third Schedule)
* Pakistan - Bank Statement Import

It has no code, menu or data of its own. Each module can also be installed
alone; see the documentation of each one.

Setup
=====

#. Install **Pakistan - Accounting** on a database with a company on the
   Pakistani chart of accounts (``l10n_pk``).
#. Set the NTN of the company, and its STRN in Accounting > Configuration >
   Settings.
#. Check the Sales Tax Mapping of the taxes and the withholding sections and
   payment codes.
#. Install **om_account_accountant** next to it for the complete Accounting
   app.

Urdu
====

Odoo has no Urdu language by default. In developer mode, add it in Settings >
Translations > Languages (locale code ``ur_PK``, ISO code ``ur``, direction
right-to-left), then activate it: the Urdu translation of the modules loads.

Coming later
============

* The Annex-A and Annex-C files, once the FBR publishes the templates of SRO
  2271(I)/2026.
* The provincial sales tax on services.
* Bank payment files and cheque printing.
