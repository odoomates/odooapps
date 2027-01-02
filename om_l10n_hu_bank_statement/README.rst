===============================
Hungary - Bank Statement Import
===============================

Reads the text statements of Hungarian banks without a file map, by the layouts the
banks publish. Installed by itself with the bank statement import on a database
with the Hungarian localization. This module is in beta.

Banks and layouts
=================

* **OTP**, OTPdirekt Electra: the traditional layouts ("Hagyomanyos OTP formatum"
  and "2."), the modified layout ("Modositott OTP formatum"), the DOS layout and
  the fixed-length 09B layout.
* **CIB**, query terminal: the SAP and SAP2 statements.

MT940 and CAMT.053 files are read by the bank statement import itself.

Features
========

* Each account goes to the journal of its number: 16 or 24 digits, or the IBAN.
* The balance after each transaction, the totals and the opening and closing
  balances are checked: a file that does not add up is refused.
* Transactions already in the journal are not imported twice.
* The partner, its account number, the message, the reference and the value date
  are kept.

Built from the published descriptions and tested with files made from them, not
with files of a bank: tell us if a file of yours is not read.

Planned
=======

K&H, MBH, Erste and Raiffeisen, and the SAP and text layouts of OTP: send us a
statement file with the personal data removed.

Credits
=======

Odoo Mates, odoomates@gmail.com
