====================
SEPA Credit Transfer
====================

This module pays vendors by SEPA credit transfer in Odoo 19 Community Edition: a batch payment of the
payment method *SEPA Credit Transfer* gives the ISO 20022 XML file (``pain.001``) to upload to the bank.
It works for every SEPA country and follows the EPC SEPA Credit Transfer implementation guidelines.

It depends on Invoicing (``account``), IBAN Bank Accounts (``base_iban``) and Batch Payments (``om_account_batch_payment``).

Features
========

* Payment method *SEPA Credit Transfer* on the bank journals in EUR (added to the existing EUR bank journals
  on install; add it to a new journal in its Outgoing Payments tab).
* File version per bank journal: ``pain.001.001.03`` (default, accepted by most banks, the French ones
  included) or ``pain.001.001.09``.
* Per bank journal: batch booking (one debit for the whole file), the initiating party name (the company by
  default), an optional initiating party identifier (e.g. a SIRET or the issuer number of your bank) with its
  issuer, and one execution date per batch or per payment date.
* Validate the batch: everything the bank would reject is checked first and listed at once, before any
  payment is posted: EUR only, IBAN of the company and of every vendor (check digits and SEPA country),
  BIC format, bank account of the vendor present, amounts from 0.01 to 999,999,999.99, BIC and address
  needed when a country outside the EEA takes part (Switzerland, United Kingdom, Monaco...).
* Names, addresses and references are written in the SEPA Latin character set (é becomes e, ß ss, & +;
  other characters are dropped) and cut to the lengths of the guidelines.
* Group header with message id, creation time, number of transactions and control sum; one payment
  information block per execution date (an execution date in the past becomes today, with a note in the
  chatter); service level SEPA, charges SLEV; debtor IBAN and BIC from the bank account of the journal.
* One transaction per payment: end-to-end id = the payment number (saved on the payment, the bank returns it
  on the statement), amount in EUR, BIC of the vendor bank when known, name and address of the vendor
  (country and address lines in 001.001.03, structured street, post code, town and country in 001.001.09),
  IBAN, and the memo of the payment as remittance information (up to 140 characters) or, when the memo is
  an RF creditor reference, a structured reference.
* Optional SEPA Instant Credit Transfer per batch (local instrument INST), when your bank offers it.
* The file is attached to the batch and to its chatter; Download Bank File and Regenerate File (a new
  message id each time). Posting and reconciliation are those of Batch Payments, unchanged.
* Batches of other payment methods keep their CSV / Excel bank file layouts.

Configuration
=============

* Set the IBAN and the BIC of the bank account of the bank journal (Journal Entries tab).
* Outgoing Payments tab of the journal: check the method *SEPA Credit Transfer* is there and set the
  SEPA options.
* The vendor bank accounts need an IBAN and must be trusted (Send Money); a BIC is optional within the EEA.

Usage
=====

* Register the payment of the bills with the method *SEPA Credit Transfer* and tick Create a Batch, or
  select SEPA payments and use Action > Create Batch.
* Open the batch, Validate, then Download Bank File and upload it to your bank.

Not included
============

Payments in other currencies than EUR. SEPA direct debit is in the om_account_sepa_direct_debit module.
