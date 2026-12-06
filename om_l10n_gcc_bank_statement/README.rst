================================
GCC - Bank Statement Import Base
================================

The base shared by the Odoo Mates bank statement modules of the GCC countries
(United Arab Emirates, Saudi Arabia, Oman, Bahrain, Qatar, Kuwait) on Odoo 20
Community Edition, built on the bank table reader of the Bank Statement Import
(``om_account_bank_statement_import``). It installs nothing else: no reports,
no tax returns.

It reads no file by itself. The bank statement module of a country (for
example ``om_l10n_ae_bank_statement`` for the UAE) adds the banks of the
country and the narration of their transfers on top of it, and is installed by
itself with the Bank Statement Import on a database with a company of that
country.

Features
========

* **Columns** written in English or in Arabic: dates, value dates, narration,
  reference, debit, credit, amount, Dr/Cr, balance, transaction id and type.
* **Balance rows** above and below the table in English or in Arabic (opening
  and closing balances).
* **Arabic digits** and the Arabic decimal and thousands separators; Arabic
  words compared with the same spelling (alef, ta marbuta, ya, short vowels).
* **Currencies** of the six countries, also written in Arabic next to an
  amount.
* **IBANs** of the six countries: length, bank code and check digits; the IBAN
  of the file finds the journal.
* A file of another country (another IBAN or currency) is left to the readers
  of the other countries.

Credits
=======

Odoo Mates, odoomates@gmail.com
