=====================
 Brazil - Accounting
=====================


The starting point of the Brazilian accounting modules of Odoo Mates. Today it installs
the Brazilian localization of Odoo Community (``l10n_br``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Brazilian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Brazil.

What Odoo Community already covers
==================================

* Brazilian chart of accounts and taxes (ICMS, ICMS ST, IPI, PIS, COFINS, ISS,
  IRPJ, CSLL, INSS, II and the CBS / IBS of the tax reform) with one report
  per tax in ``l10n_br``.
* CNPJ / CPF, cities and ZIP ranges, document types, Pix QR codes on invoices
  (``account_qr_code_emv``).
* NF-e / NFS-e need a certified provider: not in Community and not planned
  here. No SPED files, no CNAB files, no Brazilian statement layouts.

Planned (not available yet)
===========================

* **om_l10n_br_reports** - Balanço and DRE (phase 1): Balanço patrimonial, DRE
  and DFC in the Brazilian layout, from the Community chart.
* **om_l10n_br_cnab** - CNAB 240 / 400 Files (phase 1): CNAB payment and
  collection (boleto) remittance files and the return files, per bank layout.
* **om_l10n_br_tax_ledgers** - Tax Ledgers (phase 1): Entry and exit registers
  and the tax calculation per tax (ICMS, IPI, PIS / COFINS) per period.
* **om_l10n_br_sped** - SPED Exports (phase 2): SPED ECD (accounting ledger)
  export; EFD files later, once the data is complete.
* **om_l10n_br_bank_statement** - Bank Statement Import (phase 2): OFX / CSV
  statements of Itaú, Bradesco, Banco do Brasil, Santander and Caixa.
* **om_l10n_br_wht** - Withheld Taxes (phase 3): Withheld IRRF, PIS / COFINS /
  CSLL and INSS on services, with the DARF amounts per code.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Brazil - Accounting** from the Apps menu (technical name ``om_l10n_br``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: pt_BR.

Credits
=======

Odoo Mates, odoomates@gmail.com
