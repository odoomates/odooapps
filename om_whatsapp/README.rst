=======================
WhatsApp Connector Meta
=======================

This module connects Odoo 20 to the official WhatsApp Cloud API of Meta. Messages, PDFs and template
messages go out from the server: from the composer, the chatter, Discuss and automation rules, for any
number of records, with no browser open. Replies, files, statuses and reactions come in through the
webhook of the app, into the WhatsApp conversations of Discuss and the chatter of the documents. It is
a provider of WhatsApp Connector Base (``om_whatsapp_base``).

Features
========

* Connect in three values: the App ID, App Secret and access token of the app of the company in Meta
  for Developers. Odoo finds the WhatsApp business accounts and numbers of the token, registers the
  chosen number, sets the webhook of the app on itself, and sends a test message.
* Check Connection: the token, the number (quality rating, messaging limit) and the webhook, at any time.
* Text, documents, pictures, videos and audio, with the text as the caption of the first file.
* The webhook, signed by Meta with the App Secret: messages (text, files, locations, buttons), the
  sent, delivered, read and failed statuses with the reason of Meta, and reactions.
* WhatsApp usernames: Meta gives each customer a WhatsApp user ID for your business (``US.1234...``),
  their username when they chose one, and their number only when it may share it. A customer known by
  the user ID alone gets a conversation of their own, named by their username; their contact keeps
  the user ID and username (shown under the phone, and found by the search WhatsApp), and is matched
  by it, still by the number when there is one. When the number comes later, it joins the same
  conversation, and a conversation of the number made before takes the messages of the user ID.
  Replies and templates go to the number when there is one, else to the user ID. A new user ID given
  by WhatsApp (system message) replaces the old one on the conversation and the contact.
* Automation rules and scheduled actions queue their messages; the scheduled action WhatsApp: send
  the queue of Meta sends them, so that confirming an order never waits for Meta.
* The 24 hours of Meta: free text, from the composer or a conversation of Discuss, within 24 hours of
  the last message of the number; after, the conversation says so, and an approved template goes. The
  header of the conversation counts down the time left, and says Templates only once it is over.
* Templates approved by Meta: the fields of the body ({{ object.partner_id.name }}) become {{1}},
  {{2}}... with samples for the review, the report the PDF at the top. Submit to Meta, then the status
  (in review, approved, rejected with the reason) comes by itself. Changing the field behind a number
  keeps the approval; changing the text asks for a new one. The preview under the text shows the
  samples given to Meta and the footer.
* Buttons on the templates: quick replies, links (fixed, or ending with a field:
  ``https://example.com/orders/{{ object.name }}``), a call and a code to copy, within the limits of
  Meta, checked before they are submitted; shown in the preview, and brought with the templates made in
  Meta. Changing the field of a link, the code or the key of a reply keeps the approval. The buttons go
  with the approved template only: free text has none.
* A picture (JPEG, PNG) or a video (MP4) at the top of a template, in place of the PDF: sent for the
  review as a sample, then with each message. Another file of the same kind keeps the approval.
* The button Ask for the Phone Number, for a customer known by their username only: one tap gives their
  number, which joins their conversation, and their contact when it has none.
* Contacts shared by a customer come with their name and numbers.
* Message Charges: for each message sent, whether Meta charges it, and as what (service, utility,
  marketing, authentication), by month. The amounts are on the invoice of Meta. Meta gives each number
  1,000 free service messages a month (free text and files); the account counts them, and warns from 800.
* A customer who stops the marketing messages of your business in WhatsApp gets no marketing template
  any more, until they take them again; the other messages still go. Customer Identities shows who.
* A tapped quick reply comes to the conversation and to the document of the message, as an answer.
* Meta refusing a message for a moment (its rate limits, a service down): it goes again by itself after
  2, 15 and 60 minutes, and says so. Never after a timeout or a lost connection, nor when a part of it
  went out: the customer would get it twice.
* The access token, the App Secret, the two-step PIN and the verify token of the webhook are encrypted in
  the database, with a key that is not in it. The access token and the App Secret are
  never shown again (see The key of the secrets in the README of Social Inbox).
* The templates made in Meta come to Odoo by themselves: when Meta tells their status through the
  webhook, and once a day (scheduled action WhatsApp: sync the templates of Meta). Sync Templates on
  the account brings them at once. They come archived until their fields are set in place of
  {{ '1' }}, {{ '2' }}...

Configuration
=============

In Social Inbox > Configuration > Accounts, create an account with the provider Meta, save it, and click
Connect to Meta. The assistant has one task a page, with its progress across the top, a button to the
right page of Meta and a drawing of where the value is on it. It checks each value as soon as it is
pasted, and ends on a summary of the number: quality, daily limit, token, and what was set up:

1. Create your app in Meta for Developers (use case: connect with customers through WhatsApp), in
   the business portfolio of your company in Meta Business Suite (create one first if you have none).
   Meta makes the WhatsApp business account and its free test number with the app.
2. Copy its App ID.
3. Copy its App Secret (settings of the app).
4. Get a token from the Graph API Explorer of Meta (your app, a user token with the permissions
   whatsapp_business_management and whatsapp_business_messaging), and add your own number to the
   recipients of the test number (WhatsApp > API Setup > To).

When Meta does not say which WhatsApp account the token is for (a token not limited to some accounts),
the assistant asks for the WhatsApp Business Account ID, shown on the API Setup page under the number.

Odoo then finds the number (Meta gives a free test number), registers it, has Meta send the messages
to this Odoo, and sends you a test message. The temporary token works 24 hours: Make it Permanent, on
the account, guides you to the token of a system user, which never expires.

Meta sends the webhook to a public https address only: a hosted Odoo has one; a local Odoo needs a
tunnel (ngrok, cloudflared), set as its web.base.url, with web.base.url.freeze set to True. Meta calls
without a session: on a server with several databases, Odoo must find this one alone, with a dbfilter
(or db_name) that keeps it for that address. The assistant and Check Connection tell when it does not.

Automation rules are not installed with this module: to send, for example, the quotation when an order
is confirmed, install the Automation Rules app and set up the rule as described in the README of the
base module, with an approved template.

Act on a tapped button
======================

Give the quick reply a key (e.g. ``delivery_ok``). With Automation Rules, make a rule on the model
Message, On create, with the domain ``[('om_whatsapp_button', '=', 'delivery_ok'), ('model', '=',
'sale.order')]``: the message is ``record``, its document ``env[record.model].browse(record.res_id)``.
The same message is in the conversation too (model ``discuss.channel``): keep the model in the domain.

In code, extend ``_om_whatsapp_button_tapped(message, key, text, document, template)`` of
``om.social.account``: called once for each tap, of a template or of an interactive message.

The Graph API version is v23.0; the system parameter ``om_whatsapp.graph_version`` moves to a newer one.

Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>

Author & Maintainer
-------------------

This module is maintained by the Odoo Mates
