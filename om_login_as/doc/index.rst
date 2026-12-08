=============
Login as User
=============

User guide of ``om_login_as`` for Odoo 16.

1. Log in as a user
===================

1. Settings, Users & Companies, **Users**, open the user.
2. Click **Login as** in the header. The page reloads as the user, with the banner *Logged in as X (by Y)*.
3. Work as the user: what you change is saved as theirs.

The button is shown to the users with the right **Log in as Other Users** (user form, Access Rights tab, Login as User field), who
must be Settings users too. Installed on its own, the module gives this right to the administrator; installed with
the Access Manager, to nobody. It is refused for administrators, archived and portal users, and for a
user with rights you do not have.

2. Come back
============

Click **Back to me** in the banner: you are back on the user's form, as yourself. The login as also ends when you
sign out, after the time limit, or as soon as a limit is no longer met.

3. Time limit
=============

Settings, General Settings, Permissions, **Login as User**: the minutes a login as lasts at most (60 by default).

4. Where it is logged
=====================

Each start and end is a note in the chatter of the user's contact. With *User Audit & Sessions* installed, they go to the audit
log instead, and what you do as the user is logged under your name with *"By Y as X"*.
