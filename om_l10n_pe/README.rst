===================
 Peru - Accounting
===================


The starting point of the Peruvian accounting modules of Odoo Mates. Today it installs
the Peruvian localization of Odoo Community (``l10n_pe``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Peruvian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Peru.

What Odoo Community already covers
==================================

* Peruvian PCGE chart of accounts and taxes (IGV, ISC) in ``l10n_pe``, SUNAT
  identification types, document types, cities and districts; Point of Sale
  specifics (``l10n_pe_pos``).
* SUNAT e-invoicing needs an OSE / PSE provider: not in Community and not
  planned here.
* No PLE electronic books, no detracciones handling, no statement layouts, no
  IGV return records, no Peruvian bank formats.

Planned (not available yet)
===========================

* **om_l10n_pe_ple** - PLE Electronic Books (phase 1): The PLE TXT files of
  the journal and the ledger, and the sales and purchase registers as PLE
  files or through the SIRE (RVIE / RCE) that replaces them in stages.
* **om_l10n_pe_detraccion** - Detracciones (SPOT) (phase 1): Detraction
  amounts on invoices, deposits per supplier and the bulk deposit file for
  Banco de la Nación.
* **om_l10n_pe_reports** - Financial Statements (phase 1): Estado de situación
  financiera and Estado de resultados from the PCGE.
* **om_l10n_pe_igv** - IGV-Renta Monthly Records (phase 2): Monthly IGV and
  income tax prepayment records with the Form 621 figures.
* **om_l10n_pe_retention** - Retenciones and Percepciones (phase 2): Registers
  of IGV withholdings and perceptions.
* **om_l10n_pe_bank_statement** - Bank Statement Import (phase 2): Statements
  of BCP, BBVA, Interbank and Scotiabank.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Peru - Accounting** from the Apps menu (technical name ``om_l10n_pe``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: es.

Credits
=======

Odoo Mates, odoomates@gmail.com
