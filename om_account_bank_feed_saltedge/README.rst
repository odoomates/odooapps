=====================
Bank Feeds: Salt Edge
=====================

Salt Edge provider for Odoo Mates Bank Feeds (``om_account_bank_feed``):
connect the banks supported by Salt Edge through your own Salt Edge account,
with the Account Information API version 6, and fetch their transactions into
the bank journals of Odoo 20 Community.

Features
========

* **Guided setup**: two steps of their own in Connect a Bank: the Salt Edge
  account (sign-up, statuses Pending, Test and Live, Partner Program), then
  the keys (App ID, Secret, optional private key, test banks) with **Save and
  Test Connection**, the callback addresses of this Odoo to register at Salt
  Edge, the return address, and a warning when the address of Odoo
  (``web.base.url``) is not public HTTPS.
* **Callback addresses**: ``/bank_feed/saltedge/callback/success``, ``fail``,
  ``notify`` and ``destroy`` answer the notifications of Salt Edge (HTTP 200,
  nothing is read from them or changed: Odoo reads the data at each sync).
* **Settings** per company: App ID, Secret and an optional RSA private key,
  in fields hidden like passwords and visible to the administrators only.
  **Test Connection** checks the keys.
* **Request signing**: when the private key is set, every request carries the
  ``Expires-at`` and ``Signature`` headers (RSA SHA256 of
  ``Expires-at|method|URL|body``), which Salt Edge requires for the
  applications in Live status.
* **Customer**: the Salt Edge customer of the company is created at the first
  connection (``POST /customers``).
* **Connect**: a connect session (``POST /connections/connect``) with the
  consent scopes accounts and transactions, from the chosen date, automatic
  refresh, and the return to the callback page of Odoo, which receives the
  ``connection_id`` (or ``error_class``).
* **Connection**: the bank name and the status (``GET /connections/{id}``) and
  the expiry date of the active consent (``GET /consents``).
* **Accounts** (``GET /accounts``): name, IBAN or number, currency, balance.
* **Transactions** (``GET /transactions``): booked transactions read page
  after page with ``from_id``, continuing from the last one read, and pending
  transactions (``pending=true``); duplicated transactions marked by Salt Edge
  are skipped. Payer or payee, counterparty account number, original amount
  and currency, and the whole transaction are kept on the statement line.
* **Refresh**: before each sync, a background refresh is asked when Salt Edge
  allows it (``next_refresh_possible_at``); its data comes at the next sync.
* **Renew**: Renew Consent opens a reconnect session
  (``POST /connections/{id}/reconnect``).
* **Disconnect** removes the connection at Salt Edge
  (``DELETE /connections/{id}``).
* **Errors**: the class and message of Salt Edge on the connection and in the
  sync log; an expired or revoked consent marks the connection Expired; HTTP
  429 is retried a few times after the wait Salt Edge asks for.
* **Test banks**: Offer the test banks of Salt Edge (``include_sandboxes``).

Configuration
=============

1. Create your Salt Edge account and an application (Get API keys on the
   Account Information page of Salt Edge). See *Salt Edge account* below.
2. Accounting, Configuration, Bank Feeds, **Connect a Bank**, Salt Edge: the
   assistant explains the Salt Edge side, takes the App ID, the Secret and,
   for Live, the private key (also in Accounting, Configuration, Settings,
   Salt Edge), tests them, and lists the addresses to register at Salt Edge.
3. Choose the Sync From date and continue to the Salt Edge page; choose the
   bank and give your consent. Back in Odoo, link the accounts to their bank
   or card journals and click **Sync Now**.

The user guide is in ``doc/index.rst``.

Salt Edge account
=================

From the public pages of Salt Edge (check the current conditions with Salt
Edge):

* **Sign-up**: self-service, Get API keys on the Account Information page.
  Odoo Mates has no agreement with Salt Edge: each company uses its own Salt
  Edge account and keys.
* **Statuses**: *Pending* at sign-up (fake banks only, up to 10 connections);
  *Test* (real banks, up to 100 connections, valid 90 days, granted in about
  two business days, after the application and company information and valid
  callback addresses are given); *Live* (HTTPS callbacks, signed requests,
  review by Salt Edge, to submit at least 7 days before going live).
* **Partner Program**: for companies without their own PSD2 licence (an
  agreement with Salt Edge). Confirm with Salt Edge that it fits your case.
* **Pricing**: not public, ask Salt Edge.
* **Signing key**: required in Live. Generate an RSA key pair, put the public
  key in the Salt Edge dashboard and the private key (PEM) in Odoo.
* **Public HTTPS**: Salt Edge sends callbacks over plain HTTP only in Pending
  and Test; Live needs HTTPS. The consent page comes back to the address of
  Odoo (``web.base.url``): a self-hosted Odoo needs a public HTTPS address.
* **Consent**: accounts and transactions (read-only Account Information, no
  payment initiation), from the Sync From date. How long it lasts depends on
  the bank (EU rules allow up to 180 days); Odoo reminds the responsible
  before it expires and **Renew Consent** renews it.

The API address is ``https://www.saltedge.com/api/v6``. The system parameter
``om_account_bank_feed_saltedge.api_url`` replaces it, for a proxy or a test
server.

What was verified
=================

The requests and answers follow the public Salt Edge documentation
(https://docs.saltedge.com/v6/ and https://docs.saltedge.com/v6/api_reference):
authentication and signature, pagination, errors and rate limits, customers,
connect, reconnect, background refresh, connections, consents, accounts and
transactions. No real Salt Edge account was used: every flow was tested end to
end against a local server answering with the documented samples (connect from
a bank journal, consent page and return, account mapping, first sync, a second
sync without duplicates, a pending transaction then booked, a balance
mismatch, consent expiry reminder and renewal, expired consent, refused keys,
HTTP 429, signed requests, disconnect, reconciliation of a synced line), not
against the live Salt Edge API. Before going live, check the flow with your
own application in Test status and a fake bank.

Salt Edge is a trademark of its owner. This module is made by Odoo Mates and is
not affiliated with or endorsed by Salt Edge.

Support
=======

Odoo Mates, odoomates@gmail.com
