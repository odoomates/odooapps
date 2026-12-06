========================================
United Kingdom - Bank Statement Import
========================================

User guide of ``om_l10n_uk_bank_statement`` for Odoo 20.

1. Before the first import
==========================

For each bank journal (Accounting, Configuration, Journals), set its **Bank Account**: the GB IBAN of the
account (``GB29 NWBK 6016 1331 9268 19``), or the 8-digit account number with the 6-digit sort code in the
clearing number of the bank account. The file finds the journal either way.

2. Download the statement
=========================

In the online banking, export the transactions of the account in CSV (or Excel):

======================  ==============================================================================
Bank                    What is read
======================  ==============================================================================
Barclays                CSV with Number, Date, Account (sort code and account), Amount, Subcategory, Memo
Lloyds                  CSV with Sort Code, Account Number, Debit Amount, Credit Amount, Balance
NatWest                 CSV with Date, Type, Description, Value, Balance, Account Number
Starling                CSV with Counter Party, Reference, Amount (GBP), Balance (GBP)
Monzo                   CSV with Transaction ID, Name, Amount, Currency, Notes and #tags
Revolut Business        CSV with Date completed (UTC), State, Amount, Fee, Balance, Payer
Wise                    CSV with TransferWise ID, Amount, Currency, Running Balance, Payer and Payee Name
Other UK banks          CSV or Excel with a GB IBAN or pounds and a balance column
======================  ==============================================================================

These layouts are **not confirmed** by public samples of the banks.

3. Import a file
================

1. Accounting dashboard, card of a bank journal, **Import Statement**.
2. Add the file and click **Import**. Leave the journal empty when the file shows the sort code and account
   number (Barclays, Lloyds, NatWest) or a GB IBAN; choose it otherwise (Monzo, Starling, Revolut, Wise).

The opening balance comes from the balance column (or the opening balance row of Starling); lines in the newest
first order are put back in date order. Revolut fees are taken off the amount, as from the balance, and pending
or declined payments are left out. A file of another account or currency is refused for the journal.
