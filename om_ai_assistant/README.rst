=============================
AI Assistant for Every Record
=============================

A panel beside the forms and lists of Odoo, answered by the AI provider set up in the AI app (``om_ai``).

* **Ask** about the record or the list on the screen, or about anything the user may read in Odoo. The answer appears
  while it is written, with links to the records and the sources it is based on, and can be stopped.
* **Shortcuts** on a record: Summarise, What is missing?, Draft a reply, Next steps. On a list: summarise, count,
  compare.
* **What is shared is visible**: the record, or the list with its filters or ticked records, is named above the
  question and removed in one click. Values that are not saved are never sent.
* **Changes wait on a card** with the value now and the new value of each field. Apply or discard each one; an applied
  update or creation can be undone. A change runs once, only for the user it was proposed to, expires after a day, and
  is shown again when the record changed in the meantime. The AI cannot delete records or send messages.
* **Drafts** are copied, or opened in the message window of Odoo: the user sends them.
* **Conversations** are saved per user, and read by that user only. They can be renamed and deleted, and are removed by
  themselves after 90 days.
* **Privacy**: the AI reads with the rights of the user, and the privacy rules, the limits and the pause of the AI app
  apply.

Configuration
=============

#. Settings > General Settings > AI: add a provider and choose the chat model.
#. Give the users the access to the AI.
#. Under *AI Assistant Panel*, set how many days the conversations are kept; 0 keeps them.

When *AI Assistant Looks Up Records* is off, questions can be asked but nothing of Odoo is shared with the AI.

The system parameter ``om_ai_assistant.proposal_hours`` sets how long a proposed change can be applied (24 hours).

Usage
=====

#. Click the button of the assistant in the top bar, or press Alt+Shift+J.
#. Choose a shortcut or type a question; Enter sends it, Shift+Enter starts a new line.

Answers are made one after the other by the scheduled action *AI Assistant: answer questions of the panel*.

Credits
=======

Odoo Mates
