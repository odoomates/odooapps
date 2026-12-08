===============
Readonly Users
===============

User guide of ``om_user_readonly`` for Odoo 17.

1. Make a user read only
========================

1. Settings, Users & Companies, **Users**, open the user.
2. Access Rights tab: tick **Readonly User**, save.
3. From their next click, the user reads everything their groups allow and changes nothing.

Settings users cannot be read only; a user cannot untick their own box. The user list has a *Readonly User*
column (optional) and a *Readonly Users* filter.

2. What the user sees
=====================

* Lists and forms without New, Edit and Delete.
* The chatter with Send message, Log note and Activity greyed out.
* Any change that still reaches the server (a button, an import, a script) is refused with *"You are a read-only
  user: you cannot change data."*

3. What the user can still do
=============================

Their own preferences (language, time zone, signature, photo, email) and password, their Discuss settings, marking
their notifications as read, and wizards that only read, such as the options of a report. See the README for the
exact list.

4. Back to normal
=================

Untick **Readonly User** and save: the user's rights are back on their next click.
