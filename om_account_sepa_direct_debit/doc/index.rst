=================
SEPA Direct Debit
=================

User guide of the SEPA Direct Debit module (``om_account_sepa_direct_debit``)
for Odoo 20. Your customers sign a mandate; their invoices are then collected
from their bank account with an ISO 20022 XML file that you upload to your
bank.

Set up
======

1. Accounting, Configuration, Settings, **SEPA Direct Debit**: enter your
   **SEPA Creditor Identifier** (ICS in France, Gläubiger-ID in Germany), given
   by your bank or the national authority. Keep **Send Pre-notifications by
   Email** on unless you tell your customers the amount and the date another
   way (on the invoice, in the contract). Tick **Direct Debit Line on
   Invoices** to print on the open invoices of customers with an active
   mandate that the invoice will be collected by direct debit, with the
   mandate reference and the debited account (off by default).
2. Accounting, Configuration, Journals, open your bank journal in EUR:

   * **Journal Entries** tab: the bank account must carry your IBAN and BIC.
   * **Incoming Payments** tab: the method **SEPA Direct Debit** is in the
     list (on install it is added to the bank journals in EUR; for a new
     journal add a line with it). The **SEPA Direct Debit** block sets the
     file version (``pain.008.001.02`` for most banks), **First Collections
     as FRST** (only when your bank still asks for it), batch booking and a
     creditor identifier for this bank when it differs from the company one.

Mandates
========

1. Customers, **Direct Debit Mandates**, New (or the Mandates button of the
   contact). Choose the customer and the IBAN, the scheme (**Core** for any
   customer, **B2B** for businesses, who then register the mandate at their
   bank) and the type (**Recurrent** or **One-off**). The reference is
   numbered on save; type it instead for a mandate signed on paper.
2. **Print Mandate Form**, have it signed, enter the **Signature Date** and
   **Activate**.
3. A mandate is closed by **Close**, after its one-off collection, or after
   a collection sent with **Next Collection Is the Last**; **Revoke** when the
   customer withdraws it. A mandate unused for 36 months expires.

Collect
=======

1. Customers, **Collect by Direct Debit**: choose the bank and the
   collection date (the earliest one that leaves the pre-notification days is
   proposed). The open invoices in EUR due by that date, of customers with an
   active mandate, are listed; remove the ones you do not want.
2. **Create Collections**: one payment per invoice, in a new batch, and the
   pre-notification emails are sent.
3. Open the batch, **Validate**. When something is wrong (no active mandate,
   an expired mandate, a wrong IBAN, a collection date too early, a customer
   not pre-notified...) a message lists every problem and nothing is posted.
4. **Download Bank File** and upload the XML file to your bank. The file is
   also in the chatter of the batch.

A single collection can also be made from **Register Payment** on an invoice
with the method SEPA Direct Debit; the mandate of the customer is filled in.

Returns
=======

When the bank returns a collection (insufficient funds, closed account,
refund...), open the payment and **Register Return**: choose the reason code
given by the bank and the date. The journal entry of the collection is
reversed and the invoice is open again; tick **Revoke the Mandate** when no
more collections may be sent. When the bank had already credited the
collection, match the reversal with the debit of the return on the bank
statement.
