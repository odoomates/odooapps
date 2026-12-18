============
Social Inbox
============

This module brings the chats of your customers into Odoo 20, in one inbox in Discuss. It is the
base of the Odoo Mates messaging channels: a channel module (WhatsApp Connector Base) brings its
accounts and how messages travel, the Social Inbox keeps the conversations, the messages and their
status.

Features
========

* Accounts: a number or a handle of a channel, its provider, the users who answer from it, the reply
  window, whether it keeps the chats of unknown customers and shows their profile pictures.
* Conversations in Discuss, one per customer and account, shared by the users of the account: a
  Social Inbox tab in the messaging menu and in Discuss, the chat window opens on a new message, and
  what a user writes there goes out on the channel. The header opens the document the conversation
  last spoke about.
* Received messages go to the conversation, and to the chatter of the document they answer: the one
  of the message they quote, else the one of the last message sent to that customer within the reply
  window, as an answer to the message they quote. The followers get them in their Inbox, never by
  email.
* The status of every message sent (queued, sent, delivered, read, failed, cancelled), with ticks in
  the chatter and in Discuss. A failed message is in the failures of the messaging menu, and goes
  again from its status. Social Inbox > Messages lists every message, with filters.
* Read and played receipts, reactions both ways, quoted replies, voice messages, with the providers
  that can.
* Customer identities: the address, user ID, username and profile name a channel gives a customer,
  linked to their contact. A customer whose number is not shared is still found by their user ID.
* An unknown customer opens a conversation named by their address and profile name, where Create
  Contact makes their contact; the conversation and its messages move to it.
* Profile pictures of the customers without a photo in Odoo, with the providers that can read them.
* A composer (``om.social.composer``) that channel modules extend.

Configuration
=============

#. Install a channel module, e.g. WhatsApp Connector Base, and one of its providers.
#. Go to Social Inbox > Configuration > Accounts and create an account: its channel, provider,
   address and allowed users.
#. Give your users the Social Inbox access rights (User, or Administrator to manage the accounts).

The key of the secrets
======================

The access tokens and other secrets of the accounts are encrypted in the database with a key that is not
in it, and are never shown again nor exported. The key is, in this order:

* the ``om_social_key`` option of the configuration file of Odoo,
* the ``OM_SOCIAL_KEY`` environment variable,
* a file made by itself the first time, ``om_social_base/server.key`` in the data directory of Odoo.

Nothing to set up for one server whose data directory is kept. With several servers or containers for the
same database, give them all the same option (any long random text), before the upgrade or the first
account. Keep a copy of the key apart from the backups of the database.

A database restored on another server, or a key lost or changed: the secrets do not open any more. The
account says so, its messages fail with the reason, and they work again once the account is connected
again, or the key is back: copy the key file (or the option) of the first server, then
click Check Connection on the account. Everything else is as it was.

A copy of the database on the same server opens its secrets, as before. A neutralized copy has none: it
writes to no customer until an account is connected in it.

Messages refused for a moment
=============================

When a provider answers that it takes no message for a moment (too many messages, a service down), the
message is not failed: it says Will retry, with the reason, and goes again by itself after 2, 15 and 60
minutes; then it fails. Click on it to send it now, or cancel it in Social Inbox > Messages (filter Will
Retry). A message the provider did not answer for (a timeout, a lost connection) is never sent again by
itself: the customer may have it already.

For developers
==============

* A channel module adds its key to ``om.social.account.channel`` and may extend
  ``_om_social_format_address``, ``_om_social_clean_address``, ``_om_social_is_user_ref`` and
  ``_om_social_find_partner_by_address``, and register the icon and name of the channel in the
  JavaScript registry ``om_social_channels``.
* A provider module adds its key to ``om.social.account.provider`` and implements
  ``_om_social_send_<provider>(notifications)``; optionally ``_om_social_react_<provider>``,
  ``_om_social_receipt_<provider>`` and ``_om_social_picture_<provider>``, and extends
  ``_compute_capabilities`` (files, batches, sending without a user) and
  ``_om_social_free_text_until`` (a window for free text).
* A secret ``<name>`` of a provider is a computed field that is always empty, with an inverse that calls
  ``_om_social_secret_set(name, value)``, stored in a field ``<name>_encrypted`` nobody reads; the server
  reads it with ``_om_social_secret(name)``, which raises ``SecretKeyError`` when the key does not open it.
* A provider that gets a clear temporary refusal calls ``_om_social_retry_later(reason)`` on the
  notification, and its queue takes the ``ready`` ones whose ``om_social_retry_date`` is empty or past.
* Incoming data goes to ``_om_social_receive``, ``_om_social_update_status`` and
  ``_om_social_receive_reaction`` of the account; a message is posted from code with
  ``_message_om_social`` on any document with a chatter.
* A message of the Social Inbox is a ``mail.message`` of type ``om_social``; a sent one has an
  ``om_social`` notification per recipient, which holds its status.

Bug Tracker
===========

Bugs are tracked on GitHub Issues. In case of trouble, please check there if your issue has already
been reported.

Credits
=======

Authors
-------

* Odoo Mates

Maintainers
-----------

This module is maintained by Odoo Mates.
