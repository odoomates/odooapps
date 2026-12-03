==========
Bank Feeds
==========

User guide of the Bank Feeds module (``om_account_bank_feed``) for Odoo 20.
The transactions of your bank accounts come into the bank journals through a
bank feed provider (for example Salt Edge, ``om_account_bank_feed_saltedge``).

Connect a bank
==============

Open Accounting, Configuration, Bank Feeds, **Connect a Bank** (also on the
empty Bank Feeds list, in the settings, and as **Connect Bank** on a bank or
card journal). The assistant shows its steps at the top:

1. **Provider**: connect a new bank, or link a journal to an account of a bank
   already connected. The journal is optional for a new bank.
2. **The steps of the provider**: what to do at the provider and its keys
   (see the guide of the provider module).
3. **Sync From**: the first date to import, and the name of the connection.
   **Continue to the Bank** opens the page of the provider, where you choose
   the bank and give your consent. The credentials of the bank are entered
   there, never in Odoo.
4. **Accounts**: back in Odoo, the connection shows **Link Accounts** while an
   account has no journal. Link the current account to a bank journal and each
   card to a credit card journal (or a bank journal), or click **Create Bank
   Journal** / **Create Card Journal**. **Sync Now** fetches the first
   transactions; the next ones come every few hours (Sync Every in the
   settings).

Sync From
=========

Each account has its own **Sync From** date (by default the first day of the
current month), shown on the accounts of the connection. The first sync
imports the transactions from that date. Choose the day after the last line
already in the journal, or the first day of your accounting in Odoo. Changing
the date or the journal of an account reads the transactions again from that
date (the transactions already imported are still skipped). After the first
sync, the last 15 days before the last transaction imported are read again,
for the transactions the bank books late.

Duplicates
==========

* A transaction keeps the identifier given by the provider, unique per
  journal: the same transaction is never imported twice.
* Lines entered without the feed (imported from a statement file, typed by
  hand): at the first sync of an account, and for the days read again after
  the last transaction imported, a booked transaction with the same date,
  amount and label or reference as such a line (case, spaces and punctuation
  ignored) is linked to it instead of being imported again. The line keeps
  everything you did on it (reconciliation, partner); it only receives the
  identifier of the transaction.
* The matching counts: two identical transactions of the same day at the bank
  find a line each only when the journal has two such lines; the others are
  imported.
* Pending transactions (Import Pending Transactions on the connection) are
  never linked; they are replaced by the booked transaction when it comes.
* The sync log shows the number of linked transactions (Linked).

Balance check
=============

After each sync the balance given by the bank is compared with the balance of
the statement lines of the journal (posted, without the pending ones unless
they are imported). A difference shows on the account of the connection
(Difference), as a warning on the dashboard card and in the sync log. The
usual causes: an opening balance missing before Sync From, lines typed by hand,
pending transactions, a card settlement not booked yet.

Opening balance
===============

When the balance differs and the journal has **no line before the Sync From
date** of the account, the account shows **Create the Opening Balance**. After
your confirmation it creates one statement line dated the day before Sync
From, for the difference, and checks the balance again. Only accounting
administrators can do it; it is written in the sync log and on the connection.
The button is not offered when the journal already has lines before Sync From:
check those lines instead. Reconcile the opening balance line as your
accountant decides (for example with the opening balance of the bank account).

On a deferred debit card, book the settlement of the month first: the card
transactions not settled yet are not an opening balance.

Deferred debit cards
====================

With a deferred debit card, the card transactions of the month are paid by one
debit on the current account, a few days after the end of the period. Booking
the card transactions as expenses and the debit as an expense again would
count them twice. Set it up once:

1. Link the card account of the bank to its own journal (credit card or bank
   journal).
2. On that journal, Journal Entries tab, section **Deferred Debit Card**:
   **Settled From** = the bank journal that receives the debit.
3. Options: **Booking** (Suggest, Confirm by Hand by default, or Book
   Automatically), **Tolerance** (the largest difference accepted, 0 by
   default), **Window (Days)** (the debit comes at most this number of days
   after the last card transaction of the period, 10 by default), **Label
   Contains** (optional: a text of the label or reference of the debit, such
   as the card number).

After each sync, and with **Find Settlements** on the card journal, the
debits of the bank journal of the last two months that are not reconciled are
compared with the card transactions not settled yet:

* **To Confirm**: the debit equals the total of the card transactions of one
  period (after the previous booked settlement), within the tolerance. Open it
  in Accounting, Configuration, Bank Feeds, Card Settlements and click
  **Confirm**. With Book Automatically it is booked at once, unless several
  periods or cards match (then it waits for you, marked as such).
* **Booked**: the debit and the payment line of the card journal go to the
  liquidity transfer account of the company (Internal Transfer in the
  settings) and are reconciled together. The payment line is the credit the
  bank sent on the card account when there is one; otherwise it is created
  (dated as the debit) and linked when the card feed brings the payment later.
  The card journal keeps the expenses; its balance drops back by the amount
  paid.
* **Amount Differs**: with Label Contains set, a debit with that text whose
  amount does not equal the card total is reported with the difference, in the
  sync log too; nothing is booked. Check the card transactions (missing,
  pending, entered twice) or book the debit by hand, then **Dismiss** it.
* **Undo** (on a booked settlement) puts both lines back on the suspense
  account and removes the payment line it created; **Dismiss** forgets a
  suggestion. A dismissed debit is not suggested again.

Only accounting administrators confirm, dismiss and undo the settlements.
