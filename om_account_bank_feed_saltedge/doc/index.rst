=====================
Bank Feeds: Salt Edge
=====================

User guide of the Salt Edge provider (``om_account_bank_feed_saltedge``) of
Odoo Mates Bank Feeds for Odoo 20. The facts about Salt Edge come from its
public pages (docs.saltedge.com and the Account Information pages of
saltedge.com); check the current conditions with Salt Edge.

Odoo Mates has no agreement with Salt Edge. You use your own Salt Edge account
and keys; Salt Edge is a trademark of its owner.

1. Your Salt Edge account
=========================

* On the Account Information page of Salt Edge, click **Get API keys**
  (self-service sign-up), then create an application.
* **Pending**: the status of a new application. Only the fake banks of Salt
  Edge, up to 10 connections: enough to try the whole flow in Odoo (tick
  *Offer the test banks* in the assistant or the settings).
* **Test**: ask for it in the Salt Edge dashboard. Salt Edge asks for the
  information of the application and of your company, and valid callback
  addresses (step 3); it is granted in about two business days. Real banks, up
  to 100 connections, valid 90 days.
* **Live**: ask for it at least 7 days before you need it. HTTPS callbacks,
  signed requests (step 2) and a review by Salt Edge. No such limits.
* **No PSD2 licence?** Salt Edge offers a **Partner Program** to companies
  without their own PSD2 licence (an agreement with Salt Edge). Ask Salt Edge
  whether it fits your case.
* **Prices**: not public, ask Salt Edge.

2. The keys in Odoo
===================

Accounting, Configuration, Bank Feeds, **Connect a Bank**, provider Salt Edge,
step *Salt Edge Keys* (the same fields are in Accounting, Configuration,
Settings, Salt Edge):

* **App ID** and **Secret**: from the API keys of your application in the Salt
  Edge dashboard. Saved on the company, visible to the administrators only.
* **Private Key**: optional before Live, required in Live. Generate an RSA key
  pair, put the public key in the Salt Edge dashboard and paste the private key
  (PEM) here; Odoo then signs every request.
* **Offer the test banks**: the fake banks of Salt Edge.
* **Save and Test Connection**: asks Salt Edge with these keys and shows its
  answer.

3. The addresses of Odoo
========================

The same step lists the addresses computed from the address of this Odoo
(``web.base.url``):

* **Callback addresses**, to paste in the callbacks page of your Salt Edge
  application: ``<odoo>/bank_feed/saltedge/callback/success``, ``.../fail``,
  ``.../notify`` and ``.../destroy``. Odoo reads the data of the bank at each
  sync, so these addresses only acknowledge the notifications of Salt Edge.
* **Return address**: ``<odoo>/bank_feed/callback/<connection>/<token>``, sent
  to Salt Edge with each connection, with a single use token valid two hours.
  Nothing to register for it.

Salt Edge accepts plain HTTP callbacks in Pending and Test only; Live needs
HTTPS. The page of the bank consent also comes back to this address. The
assistant warns when the address is not public HTTPS (http, localhost or a
private address): for a self-hosted Odoo, set its public HTTPS address in
Settings, Technical, System Parameters, ``web.base.url`` (behind the reverse
proxy that serves it), then open the assistant again.

4. Connect the bank
===================

Next, *Sync From*: the first date to import. **Continue to the Bank** opens
the Salt Edge page: choose the bank and give your consent there (the
credentials of the bank are never entered in Odoo). Back in Odoo, **Link
Accounts**: link the current account to a bank journal and each card to a
credit card journal, then **Sync Now**. For a deferred debit card, see the
guide of Bank Feeds (``om_account_bank_feed``).

5. Consent and renewal
======================

* The consent covers the accounts and the transactions (Account Information,
  read-only: no payment can be initiated from Odoo), from the Sync From date.
* How long it lasts depends on the bank (EU rules allow up to 180 days). Odoo
  reads the expiry date from Salt Edge and shows it on the connection and the
  journal.
* A few days before it expires (Consent Reminder in the settings, 7 days by
  default) the responsible of the connection gets an activity; an expired
  consent marks the connection Expired. **Renew Consent** opens the Salt Edge
  page again, and the same connection continues.

6. Good to know
===============

* Transactions marked as duplicated by Salt Edge are skipped; pending
  transactions are imported only with *Import Pending Transactions* on the
  connection.
* The API address can be replaced with the system parameter
  ``om_account_bank_feed_saltedge.api_url`` (a proxy or a test server).
* **Disconnect** removes the connection at Salt Edge; the lines already
  imported stay.
