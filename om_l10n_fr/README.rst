===================
France - Accounting
===================

One module that installs all the French accounting modules of Odoo Mates on
top of the French localization of Odoo Community (``l10n_fr_account``),
together with the complete accounting app (``om_account_accountant``).
Install it to get everything at once, or install only the modules you need:
each of them works on its own. This module has no code of its own.

Included modules
================

* **om_l10n_fr_reports** - France - Financial Statements: the Bilan and the Compte de
  résultat in the layout of the Plan Comptable Général, and the lines of the
  3310-CA3 VAT return, on screen with drill-down and in PDF.
* **om_l10n_fr_tax_return** - France - CA3 Return Checks: the CA3 in the tax
  return workflow, with the checks of the VAT credit allocation (boxes 25, 26,
  AA and 27) before filing.
* **om_l10n_fr_fec** - FEC France - Import, Export and Validation: import the
  journal entries of a FEC file, export the FEC of a company and check a FEC
  file before sending it to the tax administration (DGFiP).
* **om_l10n_fr_asset** - France - Derogatory Depreciation: a fiscal
  depreciation plan next to the accounting plan of an asset and the
  amortissement dérogatoire booked every fiscal year on accounts 145, 6872
  and 7872.
* **om_l10n_fr_das2** - France - DAS2 Declaration: the fees, commissions,
  brokerage and royalties paid to third parties, checked and exported in the
  file format of the DGFiP.
* **om_l10n_fr_intrastat** - France - Intrastat: the statistical survey
  (EMEBI) and the VAT summary statement (état récapitulatif TVA) that replaced
  the DEB in 2022, on DEBWEB2, with the DTI+ XML files.
* **om_account_bank_statement_import_cfonb** - CFONB 120 bank statement files of
  French banks.

* **om_account_accountant** - Odoo 20 Accounting: the complete accounting app,
  with its menus and dashboards.

The modules they need (French localization, Odoo Mates assets, dynamic
reports and Intrastat Reports) are installed with them.

Installation
============

Install **France - Accounting** from the Apps menu. It
adds no menu: the menus are those of the modules above.

On a database where it is already installed, upgrading this module installs
Odoo 20 Accounting too.

Uninstalling this module leaves the included modules installed.

Credits
=======

Odoo Mates (odoomates@gmail.com). The FEC and CA3 return checks modules are
contributed by Joachim Buron Pilâtre.
