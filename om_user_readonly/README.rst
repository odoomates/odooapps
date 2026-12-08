================
Read-only Users
================

.. note::

   **Completely free, and open source (LGPL-3).** Reviews and feedback are
   welcome at odoomates@gmail.com or on GitHub. Try it on a copy of your
   database first.

One checkbox on the user form makes a user read only: they open and read
everything their access rights allow, and cannot change anything.

Features
========

* **Read-only User** checkbox on the Access Rights tab of the user form, a
  column in the user list and a *Read-only Users* filter.
* **No create, edit or delete** on any data, refused by the server whatever
  the way (web client, buttons, imports, scripts): *"You are a read-only user:
  you cannot change data."*
* **No chatter**: no message, no log note, no reaction, no activity planned or
  marked done, nobody followed or unfollowed, no file uploaded.
* Lists, kanbans and forms lose their New, Edit and Delete buttons, as Odoo
  does for missing rights.
* Settings users and the superuser can never be read only, and nobody can
  untick their own box.

What a read-only user can still write
=====================================

Only what a session needs, each time limited by Odoo's own rights and record
rules to the user's own records:

* their own user, for the fields Odoo lets every user change in their
  preferences (``user_writeable``: name, email, phone, photo, language, time
  zone, signature...), and the same fields on their own contact;
* their own password (the identity check and the password wizard);
* their own user settings (``res.users.settings`` and its volumes);
* the sign-in log, their devices and their presence (``res.users.log``,
  ``res.device``, ``res.device.log``, ``mail.presence``);
* the read state of their notifications (``mail.notification``);
* wizards (transient records), which hold no data: the options of a report
  before printing it. What a wizard then changes is refused like anything else.

Installation
============

Download the module and add it to your Odoo addons folder. Afterward, log on to
your Odoo server and go to the Apps menu. Trigger the debug mode and update the
list by clicking on the "Update Apps List" link. Now install the module by
clicking on the install button.

Usage
=====

Settings > Users & Companies > Users, open a user, tick **Read-only User** on
the Access Rights tab and save. The user's next request is read only; untick
the box to give the rights back.

Limits
======

* The user reads what their groups allow: read only takes the changes away, it
  adds no right. Give them the groups of the apps they must read.
* Code that Odoo or another module runs as the superuser (``sudo()``) on the
  user's behalf is not stopped, such as OdooBot's welcome message.

Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>

Author & Maintainer
-------------------

This module is maintained by the Odoo Mates
