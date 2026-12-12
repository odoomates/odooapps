====================
 Chile - Accounting
====================

All the Chilean accounting modules of Odoo Mates in one install, on top of the
Chilean localization of Odoo 20 Community (``l10n_cl``) and Odoo Mates
Accounting (``om_account_accountant``). This module has no code, menu or data
of its own. It is in beta.

Modules
=======

* **om_l10n_cl_honorarios** - Honorarios Withholding: the withholding on
  boletas de honorarios at the rate of the year of the bill (Ley 21.133), the
  2027 and 2028 taxes, the monthly total for F29 code 151 and the DJ 1879 data
  per provider in Excel and CSV.
* **om_l10n_cl_f29** - F29 Monthly Records: VAT debits and credits by
  document type, common-use VAT in proportion, credit carried forward updated
  by the UTM, honorarios withholding, PPM, total to pay, checks, PDF and Excel.
* **om_l10n_cl_rcv** - Purchase and Sales Register (RCV): import of the SII
  register, matching on issuer RUT, document type and folio, amounts checked,
  8-day deadline of the pending purchases, purchase type for the F29.
* **om_l10n_cl_reports** - Financial Statements: Balance de 8 columnas and
  the IFRS statements with the Chilean chart mapped.
* **om_l10n_cl_asset** - Tax Depreciation: SII useful lives, accelerated
  depreciation (one third, one tenth) and the Pro Pyme instant depreciation,
  next to the book depreciation.
* **om_l10n_cl_bank_statement** - Bank Statement Import: the Excel cartola of
  Banco BICE and the Excel or CSV statements of other Chilean banks, without a
  file map; the balances and totals of the summary of the period checked.

Each module can be installed on its own.

What Odoo Community already covers
==================================

* Chilean chart of accounts and taxes with the tax report (F29 lines) in
  ``l10n_cl``, RUT, SII taxpayer type, economic activities, document types,
  currencies and customs codes.

Planned
=======

* **Bank statements of Banco de Chile, BancoEstado, Santander and BCI**: as
  soon as we have sample statements (Banco BICE is built).
* **SII electronic documents (DTE)**: planned here. For now, they are
  available in the OCA project OCA/l10n-chile
  (https://github.com/OCA/l10n-chile).

Tell us what you need
=====================

Which report, return or bank file does your company need next? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Chile - Accounting** from the Apps menu (technical name
``om_l10n_cl``) on a database with a company on the Chilean chart of
accounts.

Translations
============

The modules ship Spanish translations (``es``).

Credits
=======

Odoo Mates, odoomates@gmail.com
