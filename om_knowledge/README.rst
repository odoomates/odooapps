=====================
Odoo Mates Knowledge
=====================

A knowledge base and wiki for Odoo 20 Community: handbooks, how-to guides,
meeting notes and project plans in a tree of articles, with access per
article, version history, full-text search, templates, a trash and comments.

Article tree
============

* A left panel with three sections: **Workspace** (everyone in the company),
  **Shared** (the people you choose) and **Private** (only you).
* Nest articles as deep as needed; expand and collapse them.
* Drag an article to reorder it, drop it on another article to move it under
  it, or drop it on a section to move it to the top of that section.
* **Favorites**: star an article to keep it at the top of the panel.

Editor
======

* The Odoo html editor, full width, with an emoji icon and a cover image per
  article.
* Type ``/`` for headings, lists, checklists, tables, images, files, quotes,
  code blocks and more.
* ``/Article`` links to another article, ``/Record`` links to a record of any
  app (a contact, a sales order, a task...).
* Readers see the article without the editor.

Access
======

* **Everyone in the Company**: can edit, can read or no access.
* **Members**: users added as readers or editors.
* Sub-articles take the access of their parent and add their own members; a
  sub-article can also have its own access.
* The access is checked on the server by record rules. Private articles are
  seen by their owner only, Knowledge administrators included.
* An article always keeps at least one editor.
* Groups: every internal user uses Knowledge; **Knowledge / Administrator**
  reads and edits all the workspace and shared articles and manages the
  templates.

Version history
===============

Every change of the text is kept (300 versions per article). The history
shows each version with its author, compares it with the current text, and
restores it; the replaced text stays in the history.

If a colleague saved the text while you were editing it, you are asked which
version to keep. Your text is not lost, also when the connection was down.

Search, templates, trash and comments
=====================================

* **Search** in the panel looks in the titles and the text of the articles
  you can read, with a snippet; the Search menu lists them with filters.
* **Templates**: meeting notes, how-to guide, project plan, decision record
  and weekly report; administrators save any article as a new template.
* **Trash**: moving an article to the trash takes its sub-articles with it;
  restore them, or delete them for good. A restored article whose parent is
  still in the trash goes back to the top of its section.
* **Comments**: the chatter under the article, open to its readers.

Comments on the text
====================

* Select some text of an article and click **Comment**: readers can comment
  too.
* Threads have replies and can be resolved and reopened; the button of the
  article lists them.
* The commented text is highlighted without changing the article, and is
  found again when the text around it, or the commented text itself, is
  edited. A thread whose text was removed stays in the list.

Embedded views
==============

* Type ``/Embedded View`` to show a live list or kanban of any kind of record,
  with a filter, inside the article.
* Each reader sees the records with their own access rights; a reader who may
  not read that kind of record sees a short notice instead.

Articles on records
===================

* The book button in the chatter of any record (contacts, projects, tasks,
  tickets...) lists its articles, and links or creates one.
* The article shows its linked records under its path.

Usage
=====

#. Open the **Knowledge** app.
#. Click the **+** of the Workspace or of the Private section, or
   **Templates** at the bottom of the panel.
#. Use **Share** on an article to choose who reads and who edits it.

Bug Tracker
===========

Bugs are tracked on `GitHub Issues <https://github.com/odoomates/odooapps/issues>`_.

Credits
=======

Authors
-------

* Odoo Mates

Maintainers
-----------

This module is maintained by Odoo Mates, odoomates@gmail.com.
