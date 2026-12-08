=============
Login as User
=============

.. note::

   **Completely free, and open source (LGPL-3).** Reviews and feedback are
   welcome at odoomates@gmail.com or on GitHub. Try it on a copy of your
   database first.

A Settings user works as another user in one click, sees their screens, fixes
what they see and comes back with *Back to me*.

Features
========

* **Login as** button on the user form, for Settings users with the right
  *Log in as Other Users* (Login as User section of the user). Installed on
  its own, the module gives that right to the administrator; installed with
  the Access Manager, to nobody until an administrator gives it.
* The web client reloads as the user: their menus, records, companies,
  language and home page. A banner says *Logged in as X (by Y)* with a
  **Back to me** button.
* **Really as the user**: what is changed is saved, as the user would save it
  (the records show the user as their author).
* **Limits**: only Settings users with the right; only active internal users; never an
  administrator, never a user with rights the Settings user does not have.
  Checked again on every request: it ends at once when a limit is no longer
  met.
* **Time limit**: 60 minutes by default (Settings > General Settings >
  Permissions > Login as User). It also ends on sign-out and with Back to me.
* **Logged**: every start and end as a note on the user's contact, or in the
  audit log when *User Audit & Sessions* is installed; there, what is done
  during the login as is written under the Settings user, *"By Y as X"*.

Installation
============

Download the module and add it to your Odoo addons folder. Afterward, log on to
your Odoo server and go to the Apps menu. Trigger the debug mode and update the
list by clicking on the "Update Apps List" link. Now install the module by
clicking on the install button.

Usage
=====

Settings > Users & Companies > Users, open a user and click **Login as**. Click
**Back to me** in the banner to come back.

Limits
======

* The session stays the Settings user's: live notifications (chat, discuss)
  keep arriving for the Settings user, not for the user logged in as.
* The sign-in rules of the user (hours, addresses) are not applied, the
  Settings user's are.

Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>

Author & Maintainer
-------------------

This module is maintained by the Odoo Mates
