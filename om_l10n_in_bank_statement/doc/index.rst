=============================
India - Bank Statement Import
=============================

User guide of ``om_l10n_in_bank_statement`` for Odoo 20.

1. What it does
===============

The Indian banks let you download the statement of an account from the net banking in Excel, CSV or text. Each
bank writes a few rows about the account above the table of the transactions and a summary or a note below it,
and names its columns its own way. This module reads these files in the Import Statement wizard of Bank
Statement Import, next to CAMT.053, MT940, OFX, QIF and CSV, without a file map.

It is installed by itself on a database with an Indian company.

2. Before the first import
==========================

For each bank journal (Accounting, Configuration, Journals), fill in its **Bank Account Number** with the account
number of the bank. Leading zeros do not matter: SBI writes ``00000031234567890`` for the account
``31234567890``.

3. Download the statement
=========================

In the net banking of your bank, open the statement of the account, choose the period and download it in Excel
(XLS or XLSX) or CSV. A PDF statement cannot be read.

======================  ==============================================================================
Bank                    What is read
======================  ==============================================================================
State Bank of India     The Excel download (a text file with tabs named .xls) and its CSV
HDFC Bank               The Excel statement (.xls) and the delimited text (.txt or .csv)
ICICI Bank              The detailed statement (.xls/.xlsx), and the statement with an amount and Cr/Dr
Axis Bank               Excel and CSV, with the opening balance row and the totals below
Kotak Mahindra Bank     Excel and CSV, amount and balance with Dr / Cr, newest first
Federal Bank            Excel and CSV, balance with DR/CR
South Indian Bank       Excel and CSV, by the names of the columns
Other banks             Excel, CSV or an HTML table, by the usual Indian names of the columns
======================  ==============================================================================

4. Import a file
================

1. Accounting dashboard, card of a bank journal, **Import Statement** (or Bank Statements, Import Statement).
2. Add the file. Several files may be added at once.
3. Leave **Journal** empty when the file has the account number above its table, and click **Import**. Choose
   the journal when the file has no account number (the delimited text of HDFC Bank).

When the bank masks the account number (``XXXXXXXX4321``), the journal is the only one whose account ends with
those digits; when two journals do, choose the journal.

The statement gets the name of the bank, the account and the period, the opening balance written in the file
(or the balance of the first row less its amount) and the closing balance. On each line:

* **Label**: the narration of the bank;
* **Partner name**: the other party of a UPI, IMPS, NEFT or RTGS transfer, when the narration has the layout of
  the bank or holds a single name; the partner is set when it is the name of exactly one company;
* **Notes**: the value date when it differs, the cheque or reference number, the UPI or UTR reference, the UPI
  ID, the IFSC code and the transaction id of the bank.

5. Checks
=========

* The balance after each transaction must be the balance before it plus its amount, and the opening and closing
  balances written in the file must agree with them. Otherwise the file is refused, with the row: it may be
  incomplete, ask your bank for it again.
* A row with an amount but a date that cannot be read stops the import, so that no transaction is lost.
* The transactions already imported are left out, also from a later download of an overlapping period, in
  Excel or in CSV.

6. A file that is not read
==========================

Make a file map in the bank statement import (Accounting, Configuration, Bank Statement File Maps), choose it on
the journal or in the wizard: with a file map, the file is read by the map, as before this module.
