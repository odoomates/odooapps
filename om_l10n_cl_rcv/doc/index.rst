=========================================
Chile - Purchase and Sales Register (RCV)
=========================================

User guide of ``om_l10n_cl_rcv`` for Odoo 20.

1. Import
=========

On the SII site, open the Registro de Compras y Ventas of the month and download the details (one CSV file for the
sales, one per state for the purchases). Accounting > RCV > Import from the SII: choose the file, the register
(purchases or sales), the period and, for purchases, the state (taken from the file name when it says REGISTRO,
PENDIENTE, RECLAMADO or NO_INCLUIR). The lines of the month are reconciled at once.

2. Reconciliation
=================

Accounting > RCV > Register Documents. Each line is:

* Matched: a posted document of Odoo has the same issuer RUT, document type and folio, and the same amounts;
* Amount Difference: same key, different net, exempt, VAT or total (the differing amounts are named);
* Only in the SII: no posted document with the key;
* Only in the Books: a posted document of the month with a document type that is in no line of the register.

A boleta summary of the sales register is compared with the total of the posted boletas of its type in the month.
Reconcile Again runs the matching after correcting documents.

3. Pending purchases
====================

Accounting > RCV > Pending Purchases: the purchases not yet accepted, with the deadline (SII reception date + 8 days,
Ley 19.983) and a status Open, Due Soon (2 days or less) or Passed. After the deadline the invoice counts as accepted.

4. Fields the RCV reconciliation expects
========================================

The reconciliation reads these fields of a posted document (``account.move``). All are fields of Odoo Community except
the SII reception date, which this module adds.

* **Document type code**: ``l10n_latam_document_type_id.code`` - Community (l10n_latam_invoice_document).
* **Folio**: ``l10n_latam_document_number`` - Community (l10n_latam_invoice_document).
* **Issuer RUT**: ``commercial_partner_id.vat`` for purchases, ``company_id.vat`` for sales - Community (base; RUT format of l10n_cl).
* **Receiver RUT**: ``company_id.vat`` for purchases, ``commercial_partner_id.vat`` for sales - Community (base).
* **Issue date**: ``invoice_date`` - Community (account).
* **Month of the register**: ``date`` (accounting date) - Community (account).
* **SII reception date**: ``om_cl_sii_reception_date`` - new, added by this module.
* **Net, exempt and VAT amounts**: ``_l10n_cl_get_amounts()`` keys ``subtotal_amount_taxable``, ``subtotal_amount_exempt``, ``vat_amount`` - Community (l10n_cl).
* **Total**: ``amount_total_signed`` - Community (account).

The amounts are in the currency of the company. The SII reception date is filled from the register when a document is
matched, and can be entered by hand on the bill.
