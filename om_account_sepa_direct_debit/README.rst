=================
SEPA Direct Debit
=================

This module collects customer invoices by SEPA direct debit in Odoo 20 Community Edition: record the signed
mandates of your customers, collect the invoices due in a batch and download the ISO 20022 XML file
(``pain.008``) for your bank. It works for every SEPA country and follows the EPC SEPA Direct Debit Core and
B2B rulebooks and their implementation guidelines.

It depends on SEPA Credit Transfer (``om_account_sepa``), which brings Batch Payments
(``om_account_batch_payment``).

Features
========

* Mandates (Customers, Direct Debit Mandates, and a button on the contact): unique mandate reference (numbered
  automatically or typed from a paper mandate), customer, IBAN and BIC, signature date, scheme Core or
  Business to Business (B2B), recurrent or one-off, pre-notification days, notes and chatter.
* States: draft (waiting for the signature), active, closed (finished, by you or after the last collection)
  and revoked. Printable mandate form (Core or B2B wording) to have signed.
* A mandate without collection for 36 months expires (Valid Until, Expired filter); the customer, scheme, type
  and signature date are locked once a collection was sent.
* SEPA creditor identifier on the company (Accounting settings), or per bank journal; checked with its
  ISO 7064 check digits.
* Payment method *SEPA Direct Debit* (incoming) on the bank journals in EUR; the mandate of the customer is
  set on the payment and shown on the customer invoice. With the setting *Direct Debit Line on Invoices* (off by
  default) the invoice PDF also says that the invoice will be collected, with the mandate and the debited account.
* Collect by Direct Debit (Customers menu): the open invoices in EUR due by a date, of customers with an
  active mandate, become one collection per invoice in a batch, with the pre-notification emails.
* Pre-notification email with the amount, the date, the mandate reference, the creditor identifier and the
  masked IBAN; the batch refuses collections not pre-notified in time (14 days by default, less when
  agreed on the mandate, or off in the settings when the customer is told another way).
* Sequence types handled for you: OOFF for one-off mandates, RCUR for recurrent ones (FRST for the first
  collection when your bank still asks for it, an option per journal), FNAL for the last collection
  (Next Collection Is the Last); one-off and final collections close the mandate.
* Mandate amendments: a new mandate reference, creditor identifier or debtor account is sent once with the
  original values (``SMNDA`` for an account at another bank).
* Validate the batch: everything the bank would reject is checked first and listed at once, before any
  payment is posted: EUR only, creditor identifier, IBAN of the company and of every customer, BIC, mandate
  active, signed and not expired, one collection per one-off mandate, the collection date at least one
  TARGET business day after today, the pre-notification.
* File version per bank journal: ``pain.008.001.02`` (default, accepted by most banks) or
  ``pain.008.001.08``; one payment information block per collection date, scheme and sequence type; the
  same character set, lengths and address rules as the credit transfer file.
* Register Return on a collection (R-transactions with their ISO reason codes): the journal entry is
  reversed, the invoice is open again, and the mandate can be revoked (closed account, no mandate...).
* Batches of other payment methods keep their flow.

Configuration
=============

* Accounting settings, SEPA Direct Debit: the SEPA creditor identifier, the pre-notification options and
  *Direct Debit Line on Invoices*.
* The bank journal needs its IBAN (and BIC); in its Incoming Payments tab add the method *SEPA Direct
  Debit* if it is not there, and set the file version and options.

Usage
=====

* Create the mandate of a customer, print it, have it signed, enter the signature date and activate it.
* Customers, Collect by Direct Debit: choose the collection date, check the invoices, Create Collections.
* Open the batch, Validate, then Download Bank File and upload it to your bank.

Not included
============

Payments in other currencies than EUR, electronic mandates (e-signature) and the import of bank status
reports (pain.002).
