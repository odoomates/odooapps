===========================
Chile - F29 Monthly Records
===========================

The monthly F29 of a Chilean company prepared from the posted documents and
the Chilean tax report of Odoo 20 Community (``l10n_cl``), on the shared Tax
Returns module of Odoo Mates (``om_account_tax_return``). This module is in
beta.

Features
========

* **VAT debits** by document type: exports (585/20), exempt sales (586/142),
  invoices (503/502), boletas (110/111), debit notes (512/513), credit notes
  (509/510), total 538.
* **VAT credits**: invoices (519/520), supermarkets (761/762), fixed assets
  (524/525), credit notes and debit notes received (527/528, 531/532),
  imports (534/535, 536/553), purchases without credit (564/521, 584/562),
  total 537.
* **Common-use VAT** credited in the proportion of taxed sales of the year
  (or a proportion entered by hand), the rest and the non-recoverable VAT
  shown on their own lines.
* **Credit carried forward** (504) from the previous F29, updated by the
  variation of the UTM (UTM values entered month by month).
* **Result**: VAT to pay (89) or credit for next month (77); withholding on
  fees (151, from the Honorarios module when installed, else from the tax
  report); PPM (gross income 563 x rate 115 = 62) at the rate of the company;
  total to pay (91).
* **Credit and debit notes correcting an earlier period** on their own line.
* Figures changed by hand kept, checks before filing, due date, Excel and PDF
  working papers, filing with the SII folio.
* With the RCV module, the purchase type of the register (business, fixed
  asset, common-use, non-recoverable, supermarket) places the VAT.

Other lines of the form (single tax of workers, specific and additional
taxes, refunds...) are entered on the SII site. Nothing is sent to the SII.

UNCONFIRMED: the code numbers follow the SII F29 instructions as read; the
proportion counts exports as taxed sales (our reading).

Credits
=======

Odoo Mates, odoomates@gmail.com
