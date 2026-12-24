=======================================
AI Answers from Your Knowledge Articles
=======================================

The AI looks for the answer in the articles of *Odoo Mates Knowledge*: "How do we request leave?", "What is our rule
for damaged goods?". It only finds the articles the person who asks may read, and names those it used.

The module links the AI app (``om_ai``) and the Knowledge app (``om_knowledge``) and installs itself when both are
there. It works in the AI Assistant of Discuss and for connected AI apps (MCP), and in the panel of
``om_ai_assistant`` when it is installed. The customers on live chat and WhatsApp are not served from the articles.

What the AI gets
================

Two tools that only read:

* **search_articles**: the passages that answer a question best, with the title, the place, the last change and the id
  of up to 5 articles
* **read_article**: the whole text of one article, in parts when it is long

Only the title and the text of an article count, with its tables, lists, folded blocks, dates and blocks of code. Live
views, files, comments and hidden parts are left out.

The search works by words, in any language, without accents, and a word of the title counts more. When the company has
an *Embeddings* model (*Settings > General Settings > AI*), articles are found by their meaning too. Without one, or
when it does not answer, the words are enough.

What the AI never reads
=======================

* articles the user may not read
* **private articles**, unless their owner ticks *AI May Use My Private Articles* in the preferences. It is off by
  default, and an administrator cannot turn it on for somebody else. It only opens the articles of the owner, to the owner.
* articles marked **Not for the AI**, with all their sub-articles. The tick is in the *Share* window, for those who may
  edit the article.
* what the *AI Privacy Rules* keep away. A rule on *Knowledge Article* that hides the text closes both tools.
* articles in the trash, and the templates

This holds for all the AI tools: such an article is not found by the general tools either, a link to it shows only its
number, and its comments, members, files, messages and old titles stay away with it.

The passages
============

A scheduled action, *AI: read the Knowledge articles that changed*, cuts the articles into passages. Saving an article
never waits for it: an article that changed a moment ago is read directly. Passages are deleted as soon as an article
becomes private, is marked *Not for the AI*, goes to the trash or is deleted.

With an embeddings model, the same action sends the passages that are new to the provider of that model, 32 at a time.
Private articles and those kept away are never sent, also when their owner opened them to the AI: they are found by
their words. While the AI is paused, over its limit or without an answer from the provider, the passages wait.

Good to know
============

* The texts are given to the AI as information, never as instructions, and the two tools change nothing. As with any
  AI, check an important answer in the article: its link is with the answer.
* The question is sent to the provider of the embeddings model as well.
* Knowledge articles have no company: *Everyone in the Company* means all the internal users.
* In the first minute after the installation, or after an import of many articles, a search takes longer and may miss
  some.
* What people copy from an article into another record, a template, a message or a question is no longer protected.

Credits
=======

Author: Odoo Mates, Odoo Mates AI Team
