===================
WhatsApp Broadcasts
===================

Send a template approved by Meta to many contacts, from the official WhatsApp Cloud API account of the
module WhatsApp Connector Meta (``om_whatsapp``), and follow what becomes of each message.

Features
========

* Recipients from saved lists, a filter on the contacts, or both. Each number gets a broadcast once.
* Before sending: how many contacts get it, and how many do not and why (no number, invalid number, number
  of another contact, opted out). The preview shows the message of a real contact; a test goes to one number.
* Each contact gets the template in their language, when Meta approved the same template in it.
* Now or at a date, from a scheduled action. Pause, resume, cancel.
* Never twice: each message is saved before Meta is called. When Meta does not answer, or Odoo stops in
  between, the message may have gone out: it is marked so, and never sent again.
* The messaging limit of the number (customers in 24 hours) is respected, with the templates sent from
  documents counted too; the rest goes by itself later. An own lower limit can be set on the account.
* When Meta refuses for the quality, the policy, the payment or the connection, all the broadcasts of the
  account stop with the reason, until a WhatsApp administrator resumes them.
* Statistics: queued, sent, delivered, read, replied, failed, opted out. The failed messages go again by hand.
* Opt-out: a message that is only STOP, or another word of the account, adds the number to the phone
  blacklist of Odoo, and the customer is told once. Broadcasts and marketing templates skip these numbers.
* The answer of a customer opens their conversation in Discuss, after the broadcast message it answers.
* The date and the source of the opt-in on the contact, with a warning for the contacts without it.

Broadcasts are refused from the accounts that are not official (WhatsApp Web, a linked phone, Click to
Chat): WhatsApp blocks the numbers that send many messages like that.

Configuration
=============

1. Connect a Meta account (WhatsApp Connector Meta), and have a template about contacts approved. A marketing
   template should tell how to opt out, for example "Reply STOP to get no more offers".
2. Give the users the group WhatsApp Broadcasts / User, and allow them on the account.
3. On the account, tab Broadcasts: the opt-out words, the confirmation, the own daily limit.

Then WhatsApp > Broadcasts. Meta charges marketing messages.

Limits
======

* The template has a text, a footer and buttons; not a picture, a video or the PDF of a report at the top.
* The messages go one after the other: the answer time of Meta sets the pace.
