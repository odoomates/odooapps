========================
 Singapore - Accounting
========================


The starting point of the Singapore accounting modules of Odoo Mates. Today it installs
the Singapore localization of Odoo Community (``l10n_sg``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Singapore modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Singapore.

What Odoo Community already covers
==================================

* Singapore chart of accounts and GST taxes with the GST F5 report in
  ``l10n_sg``, UEN on partners and companies, PayNow QR codes on invoices.
* InvoiceNow (Peppol) e-invoicing (``account_peppol``, ``l10n_sg_ubl_pint``).
* No GST return records, no IRAS Audit File (IAF), no SFRS statement layouts,
  no GIRO / FAST payment files, no capital allowances.

Planned (not available yet)
===========================

* **om_l10n_sg_gst** - GST F5 / F7 Return (phase 1): Quarterly return records
  on the Community F5 report, corrections (F7), checks, due dates.
* **om_l10n_sg_iaf** - IRAS Audit File (IAF) (phase 1): The IRAS Audit File of
  purchases, supplies and the ledger for GST audits.
* **om_l10n_sg_reports** - SFRS Financial Statements (phase 1): The four
  statements on the shared IFRS module, Singapore labels, SFRS for small
  entities.
* **om_l10n_sg_bank_payment** - GIRO / FAST Payment Files (phase 2): Bulk
  payment files of DBS, OCBC and UOB from batch payments.
* **om_l10n_sg_bank_statement** - Bank Statement Import (phase 2): CSV
  statements of DBS, OCBC and UOB.
* **om_l10n_sg_asset** - Capital Allowances (phase 3): Section 19, 19A and
  low-value asset allowances next to the book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Singapore - Accounting** from the Apps menu (technical name ``om_l10n_sg``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Credits
=======

Odoo Mates, odoomates@gmail.com
