===================================================
Indonesia - Financial Statements (SAK / SAK EP)
===================================================

Financial statements for Indonesian companies on top of the Indonesian
localization of Odoo Community (``l10n_id``), on Odoo 20 Community Edition.
Built on the shared IFRS Financial Statements module (``om_account_ifrs``):
this module places every account of the Indonesian chart of accounts and gives
the Indonesian wording.

Features
========

* **Laporan Posisi Keuangan** (Statement of Financial Position) with the usual
  Indonesian line items: prepaid taxes (pajak dibayar di muka), taxes payable
  (utang pajak), accrued expenses (beban akrual), appropriated and
  unappropriated retained earnings.
* **Laporan Laba Rugi dan Penghasilan Komprehensif Lain** by nature or by
  function, **Laporan Arus Kas** (indirect method) and **Laporan Perubahan
  Ekuitas**, with the previous year.
* **Framework** SAK (converged with IFRS) or SAK EP (private entities) in the
  heading of the statements.
* **Labels** in the language of the user (Indonesian with the ``id_ID``
  language) or bilingual, English and Indonesian side by side.
* **Rupiah**: in rupiah and sen, rounded to the rupiah, in thousands or in
  millions. PDF, Excel and drill-down to the journal items.
* **Mapping** by the template of the account, then by the first digits of its
  code (accounts added to the chart), then by its type; editable per company in
  the IFRS Statement Mapping.

Where
=====

Accounting > Reporting > IFRS Statements; Accounting > Configuration >
Settings (framework, labels); Accounting > Configuration > IFRS Statement
Mapping.

Not confirmed
=============

The lines and their order are our reading of PSAK 201 (Penyajian Laporan
Keuangan) and of the SAK EP illustrative statements; check them with a local
accountant. SAK EMKM (micro entities) has no layout of its own.

Sources
=======

* SAK EP, Ikatan Akuntan Indonesia (IAI).
* PSAK 201 Penyajian Laporan Keuangan, IAI.

Credits
=======

Odoo Mates, odoomates@gmail.com
