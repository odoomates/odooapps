============
WhatsApp Bot
============

Answer the customers who write on WhatsApp with a bot made in a form: no code, no AI, no outside service.

Features
========

* Steps: message (with a picture or a file), menu, question, condition, documents of the customer, WhatsApp
  template, hand over to a person, end.
* Menus of up to 3 buttons or a list of up to 10 choices. Where WhatsApp has no buttons the choices are numbered, and
  the customer answers with the number, the name or another word of the choice.
* Questions whose answer is checked (text, number, email, date), kept, and shown in the next texts.
* The bot starts on every new conversation, on the first message of the day, or on its start words only.
* Opening hours, with another message outside them.
* Hand over: after wrong answers, on the words of the customer, or as a step. The people chosen are told, with the
  answers given. The bot is silent as soon as a user answers, in Odoo or on the phone, until the chat is given back
  or the time set passes.
* Documents are shown only to the contact who has the number and is the only one; with several contacts, a person
  takes over, or a code goes to the email address of the contact.
* Opt-out words and opted-out numbers get no answer. A limit of messages per hour stops a loop with another bot.
* Try the bot in Odoo without sending anything; a check finds the steps that lead nowhere or go round for ever.
* Conversations, where they stopped, the answers and the hand overs, as a list, pivot and graph.

Orders, invoices and deliveries come with the modules ``om_whatsapp_bot_sale``, ``om_whatsapp_bot_account`` and
``om_whatsapp_bot_stock``, the buttons of the Meta Cloud API with ``om_whatsapp_bot_meta``. They install themselves.

Configuration
=============

1. Connect an account that sends by itself: WhatsApp Connector Meta or WhatsApp QR.
2. WhatsApp > Bots: make a bot, or look at the examples of the demo data. Choose its accounts and add its steps.
3. Try It, correct what the form shows in red, then Start Answering.

Users see the conversations of the WhatsApp accounts they are allowed on. WhatsApp administrators make the bots.

Limits
======

* Not for the accounts WhatsApp Web and Click to Chat, which do not send by themselves.
* The bot sees the documents of the contact and of its addresses, not the ones of its company.
* A message older than one hour is left to a person.
* The bot answers from a scheduled action, a moment after the message arrives.
