=====================================
United Kingdom - Bacs Payment Files
=====================================

User guide of ``om_l10n_uk_bacs`` for Odoo 20.

1. The bank journal
===================

Accounting, Configuration, Journals, the bank journal that pays the vendors:

* **Bank Account**: the account of the company, as a GB IBAN or an 8-digit account number with the 6-digit
  sort code.
* In the Outgoing Payments, the **Bacs Direct Credit** method is added on UK companies.
* **Service User Number**: the 6-digit SUN given by your bank when you joined Bacs.
* **Account Name in Bacs Files** (18 characters at most) and the **work code**: Bacs 3-day cycle or Faster
  Payments.

2. The vendors
==============

Each vendor needs a bank account with a GB IBAN or a sort code and an 8-digit account number (7 digits get a
leading zero), allowed for outgoing payments.

3. Make the file
================

1. Pay the bills with the **Bacs Direct Credit** method, from the bank journal.
2. Select the payments, **Create Batch Payment**.
3. On the batch, **Validate**: the problems are listed together; once fixed, the Standard 18 file is made,
   attached to the batch and numbered with the next file serial.
4. **Download Bacs File** and upload it to your bank or bureau. **Regenerate Bacs File** makes it again after a
   change.

The processing day is the date of the batch, at the earliest the next working day (Monday to Friday): bank
holidays are not known to the module, choose another date for the batch around them.

4. Bank portals
===============

For a bank that takes a CSV instead (NatWest Bankline bulk payments, HSBCnet...), make a **bank file layout**
in Batch Payments with the values **Sort Code (UK)** and **Account Number (UK, 8 digits)** and choose it on the
journal.
