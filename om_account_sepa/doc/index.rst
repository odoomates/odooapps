====================
SEPA Credit Transfer
====================

User guide of the SEPA Credit Transfer module (``om_account_sepa``) for Odoo 20.
A batch of vendor payments becomes the ISO 20022 XML file that your bank takes
for a SEPA credit transfer order.

Set up the bank journal
=======================

1. Accounting, Configuration, Journals, open your bank journal (in EUR).
2. **Journal Entries** tab: the bank account must carry your IBAN; set the BIC
   of the bank too (needed only when a country outside the EEA takes part,
   but most banks like it).
3. **Outgoing Payments** tab: the method **SEPA Credit Transfer** is in the
   list (on install it is added to every bank journal in EUR; for a new
   journal add a line with it). The **SEPA Credit Transfer** block below sets:

   * **SEPA File Version**: ``pain.001.001.03`` for most banks (French banks
     included), ``pain.001.001.09`` when your bank asks for it.
   * **Batch Booking**: one debit on your statement for the whole file.
   * **Execution Date per Payment**: off, the file asks for the date of the
     batch; on, one execution date per payment date.
   * **Initiating Party Name**: the company name when empty.
   * **Initiating Party Identifier** and **Identifier Issuer**: only if your
     bank gave you one for its files (in France for example a SIRET or the
     issuer number of the contract with the bank).

Vendor bank accounts
====================

Each vendor needs a bank account with an IBAN of a SEPA country, trusted for
sending money (Send Money on the bank account). The BIC is optional within the
European Economic Area; for Switzerland, the United Kingdom, Monaco, San
Marino, Andorra, the Vatican and the Channel Islands the BIC and the city and
country of the vendor are needed.

Pay the vendors
===============

1. Select the bills, **Pay**, choose the bank journal and the method **SEPA
   Credit Transfer**, tick **Create a Batch**. Or select SEPA payments in the
   list of payments and use **Action, Create Batch**.
2. Open the batch (Vendors, Batch Payments). Tick **Instant Transfer** if you
   want a SEPA Instant Credit Transfer and your bank offers it for files.
3. **Validate**. When something is wrong (an IBAN that does not pass its
   check digits, a missing bank account, a vendor outside SEPA, another
   currency than EUR...) a message lists every problem and nothing is posted.
4. **Download Bank File** and upload the XML file to the web banking of your
   bank. The file is also in the chatter of the batch.

**Regenerate File** writes a new file with a new message id, for example after
changing the SEPA options. Reset the batch to draft to change its payments.

What the file holds
===================

* The vendor name, address and the memo of the payment are written in the SEPA
  character set: accents are removed (é becomes e), ß becomes ss, & becomes +,
  other characters are dropped, and the texts are cut to the SEPA lengths (70
  for names, 140 for the remittance information).
* The memo of the payment (the bill reference) is the remittance information.
  A memo that is an RF creditor reference (ISO 11649) goes as a structured
  reference.
* Each payment has its end-to-end id, the payment number, shown on the payment
  as **SEPA End-to-End Reference**: the bank returns it on the statement.
* An execution date in the past becomes today; the chatter says so.

Reconciliation
==============

Nothing changes: the bank shows one transaction for the batch (with Batch
Booking) and Batch Payments reconciles it with all the payments of the batch.
