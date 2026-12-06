================================
GCC - Bank Statement Import Base
================================

User guide of ``om_l10n_gcc_bank_statement`` for Odoo 20.

1. What it does
===============

It is the common base of the bank statement modules of the GCC countries (United Arab Emirates, Saudi Arabia,
Oman, Bahrain, Qatar, Kuwait). It is installed by them; it needs only the Bank Statement Import
(``om_account_bank_statement_import``) and installs no report, tax return or other accounting module.

It reads no file by itself: install the bank statement module of your country (for example UAE - Bank Statement
Import). That module comes by itself once the Bank Statement Import is installed on a database with a company of
the country.

2. What the country modules get from it
=======================================

* The names of the columns of the bank statements in English and in Arabic (Transaction Date, Value Date,
  Narration, Debit, Credit, Amount, Dr/Cr, Balance... and التاريخ, البيان, مدين, دائن, الرصيد...).
* The opening and closing balance rows written in English or in Arabic.
* Arabic digits (٠١٢٣٤٥٦٧٨٩) and the Arabic decimal and thousands separators.
* The currencies of the six countries, by their codes or as written in Arabic next to an amount.
* The IBANs of the six countries: length, bank code and check digits, used to find the journal of the file.
* A file with the IBAN or the currency of another country is left to the readers of the other countries.

3. For a country module
=======================

* ``parsers/gcc_bank.py``: ``GccBankReader``, the reader to subclass with ``country`` (``AE``, ``SA``, ``OM``,
  ``BH``, ``QA`` or ``KW``), ``statement_key``, the banks of the country (``detect_bank``, ``bank_name``) and the
  narration of their transfers, then to register with ``account.statement.import._om_bank_table_readers()``. The
  helpers ``normalise``, ``words`` and ``key`` compare Arabic and English words.
* ``parsers/gcc_iban.py``: ``CURRENCIES``, ``IBANS`` and ``iban_parts`` (country, bank code and account of a GCC
  IBAN), plain Python that any module may import.
* The country module depends on ``om_account_bank_statement_import``, its Community localization and this module.
