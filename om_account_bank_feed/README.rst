==========
Bank Feeds
==========

Fetch the transactions of your bank accounts automatically into the bank
journals of Odoo 20 Community: connect the bank once through a bank feed
provider, map its accounts to the journals, and the new transactions arrive
every few hours, without duplicates, ready to reconcile.

This module is provider-neutral: each provider is a module of its own. The
first one is **Salt Edge** (``om_account_bank_feed_saltedge``).

Features
========

* **Guided setup**: Connect a Bank (Accounting, Configuration, Bank Feeds, the
  Connect Bank button of a journal, the settings, or the empty Bank Feeds
  list) leads through numbered steps: the provider, the steps of the provider
  (for Salt Edge: the account, the keys, the addresses to register), Sync
  From, the consent at the bank, then the accounts linked to their bank or card
  journals (Create Bank Journal, Create Card Journal). The journal is optional:
  without it, each account of the bank is linked after the consent.
* **Connections** per company: provider, bank, status (Not Connected,
  Connected, Expiring Soon, Expired, Error), consent expiry date, last sync,
  error message and the bank accounts of the connection.
* **Bank accounts** of the connection: provider account ID, name, IBAN or
  number, currency, balance and balance date given by the bank, the bank
  journal it feeds (one account per journal, in the currency of the account),
  and the first date to fetch (by default the first day of the current month).
  **Create Journal** creates the bank journal of an account.
* **Bank journal**: a Bank Feed section on the journal form (Connect Bank,
  status, last sync, Sync Now, Renew Consent, Disconnect), the status and a
  sync button on the dashboard card, and Connect Bank Feed / Sync Bank Feed in
  the card menu. The journal gets the Bank Feed statements source.
* **Sync** every 4 hours (Sync Every in the settings) and with **Sync Now**:
  the transactions become bank statement lines of the journal, with label,
  amount, partner name, account number, original currency and amount, and the
  transaction as given by the provider in the transaction details.
* **No duplicates**: each line keeps the identifier of the transaction at the
  provider, unique per journal; a transaction already imported is skipped.
  After the first sync, a few days before the last transaction are read again
  for the transactions the bank books late.
* **Lines imported earlier**: at the first sync of an account, and for the
  days read again after the last transaction imported, a booked transaction
  that matches a line of the journal entered without the feed (imported from a
  file, typed by hand) on the same date, amount and label or reference (case,
  spaces and punctuation ignored) is linked to that line instead of being
  imported again. One line per transaction: two identical transactions of the
  same day at the bank find a line each only when the journal has two. Pending
  transactions are never linked. The log counts the linked transactions.
* **Booked and pending**: only booked transactions by default. With Import
  Pending Transactions (on the connection), pending ones are imported marked
  as pending, replaced by the booked transaction when it comes, and removed
  when the bank no longer reports them (unless reconciled).
* **Partners**: the partner is set only when it is certain: the one partner
  owning the bank account of the other party, else the one company with
  exactly the name written by the bank.
* **Balance check** after each sync: the balance of the bank against the
  balance of the statement lines of the journal, with a warning on the
  account, the dashboard card and in the log when they differ.
* **Opening balance**: when the balance differs and the journal has no line
  before the Sync From date of the account, **Create the Opening Balance**
  creates one line dated the day before Sync From for the difference
  (administrators only, after a confirmation, written in the log and on the
  connection).
* **Deferred debit cards**: a card journal (credit card or bank) set as
  *Deferred Debit Card, Settled From* a bank journal keeps its transactions;
  the monthly debit on the bank journal that equals the card transactions of
  one period (within the tolerance, at most Window days after the period, and
  containing the optional label text) is suggested in Card Settlements, or
  booked automatically (Booking: Book Automatically, when only one period
  matches). Booked, the debit and the payment line of the card journal (the
  one the bank sent, else a new line) go to the liquidity transfer account of
  the company and are reconciled together: the expenses stay in the card
  journal, the debit is a transfer, nothing is counted twice. A debit with the
  label text and another amount is reported (Amount Differs), never booked.
  Undo puts both lines back on the suspense account. A payment line created
  this way is linked when the card feed brings it later.
* **Sync logs**: imported, already imported and pending transactions, warnings
  and errors, per account; logs older than 180 days are removed.
* **Consent reminders**: a daily check marks the connections whose consent
  expires within Consent Reminder (Days) (7 by default, per company) and
  schedules an activity for the responsible; an expired consent is marked
  Expired with another activity. **Renew Consent** sends the user to the
  renewal page of the provider and back.
* **Callback** page for the consent pages of the providers: the return URL
  carries a random token valid two hours and used once, the user must be an
  accounting administrator of the company of the connection.
* **Disconnect** removes the connection at the provider; the statement lines
  already imported stay.

Configuration
=============

1. Install a provider module, such as ``om_account_bank_feed_saltedge``.
2. Accounting, Configuration, Bank Feeds, **Connect a Bank** (or **Connect
   Bank** on a journal): follow the steps of the provider (its keys), choose
   the Sync From date and continue to the page of the provider to give your
   consent.
3. Back in Odoo, click **Link Accounts** and link each bank account to its
   bank or card journal, or create the journal from the line.
4. Click **Sync Now**. The next transactions come with the scheduled sync.
5. For a deferred debit card, open the card journal and set **Settled From**
   (Journal Entries tab of the journal, section Deferred Debit Card).

The user guide is in ``doc/index.rst``.

Accounting, Configuration, Bank Feeds lists the connections and the sync logs.

Security
========

Accounting administrators manage the connections, create the opening balance
and confirm, dismiss or undo the card settlements (checked on the server);
bookkeepers see them and can sync. Nothing of Odoo Mates is embedded: each company uses its own
provider account and keys, which the provider modules keep in fields visible
to the administrators only.

Adding a provider
=================

A provider module adds its value to the ``provider`` selection of
``bank.feed.connection`` and overrides, for that value:
``_provider_start_consent``, ``_provider_renew_consent``,
``_provider_handle_callback``, ``_provider_fetch_accounts``,
``_provider_fetch_transactions``, and optionally ``_provider_refresh`` and
``_provider_disconnect``. The docstrings describe the values they return.
Errors are raised as ``BankFeedError``, with ``expired=True`` when the consent
must be renewed.

Support
=======

Odoo Mates, odoomates@gmail.com
