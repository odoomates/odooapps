=====================================
United Kingdom - Bacs Payment Files
=====================================

Pay UK vendors with a **Bacs Standard 18** file made from a batch payment of
the Odoo Mates Batch Payments module (``om_account_batch_payment``), on Odoo
20 Community Edition.

Features
========

* **Bacs Direct Credit** payment method on the bank journals of UK companies,
  with the Service User Number (SUN), the account name in the files and the
  work code (Bacs 3-day cycle or Faster Payments) per journal.
* **Standard 18 file** from a vendor batch payment: the volume, header and user
  header labels, one credit record per payment in pence (transaction code 99),
  the contra record debiting the account of the company (code 17), the end of
  file and the totals; the processing day is moved to the next working day.
* **Checks before posting**, listed together: SUN and bank account of the
  journal, 6-digit sort code and 8-digit account number (or a GB IBAN) of each
  vendor, GBP only, names in the Bacs character set, amount limits.
* A file serial per company, the file attached to the batch, Regenerate.
* **Sort code** and **8-digit account number** as values of the bank file
  layouts of the batch payments, for the bulk payment CSV of NatWest Bankline,
  HSBCnet and other bank portals.

Not confirmed yet
=================

The Standard 18 layout follows the published guides of the banks; the exact
labels some bureaux ask for (the HDR2 and UHL1 fields) may differ: test the
first file with your bank or bureau.

Credits
=======

Odoo Mates, odoomates@gmail.com
