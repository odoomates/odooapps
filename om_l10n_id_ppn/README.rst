=========================================
Indonesia - SPT Masa PPN and Input VAT
=========================================

The monthly VAT return of Indonesia (SPT Masa PPN) from the books, on top of
the Indonesian localization of Odoo Community (``l10n_id``) and its e-Faktur
output for Coretax (``l10n_id_efaktur_coretax``), on Odoo 20 Community
Edition. Built on the shared Tax Returns module (``om_account_tax_return``).

Features
========

* **Return per company and month**: exports (A1), domestic deliveries with the
  VAT collected by the company (A2), deliveries to VAT collectors with codes 02
  and 03 and the VAT they withhold, VAT not collected (code 07) and exempt
  (code 08), luxury goods sales tax (PPnBM), input VAT on imports and foreign
  services, creditable domestic purchases, input VAT not credited, the
  overpayment brought forward and carried forward or asked back, the VAT to
  pay. Each box opens its journal items; adjustments and figures changed by
  hand are kept on recompute. Amounts in whole rupiah.
* **SPT Masa PPN Mapping**: the taxes of ``l10n_id`` have no tax grids, so
  each tax gets a box from the tax of the chart it comes from (else from its
  tax group and type). The box can be changed for taxes of your own.
* **Vendor bills**: the number of the supplier e-Faktur (17 digits, the first
  two the transaction code 01-10, checked), its date, the import document
  (PIB) and whether the input VAT is credited. A vendor refund keeps the
  number of the returned e-Faktur.
* **Checks before filing**: taxes in no box, sales without an e-Faktur
  generated for Coretax, collector taxes without code 02 or 03, credited
  bills without a valid e-Faktur number or without the PIB, the same supplier
  e-Faktur on two bills, refunds without the returned e-Faktur, documents
  entered after a month was filed, overpayment brought forward that differs
  from the previous return.
* **Retur Faktur Masukan XML** of the vendor refunds of the month, in the
  Coretax template "Retur Faktur PM" v1.1.
* Excel and PDF working papers, billing code / NTPN, filing reference, Tax
  Closing.

The e-Faktur output (sales) stays with ``l10n_id_efaktur_coretax``; this
module does not change it. The return is filed by hand in Coretax.

Where
=====

Accounting > PPN; Accounting > Configuration > SPT Masa PPN Mapping; the
vendor bill, tab Other Info.

Not confirmed
=============

From secondary sources, to check with a local accountant: the due date of
payment and filing (end of the following month), the numbering of the boxes
of the Coretax form (the module uses its own A1-C7 labels) and crediting
input VAT in a later period (not done: the input VAT goes in the month of the
bill).

Sources
=======

* PMK 131/2024 (12 % rate, other tax base 11/12), JDIH Kemenkeu.
* SPT Masa PPN in Coretax, pajak.go.id.
* Coretax XML templates (Retur Faktur PM v1.1), pajak.go.id.

Credits
=======

Odoo Mates, odoomates@gmail.com
