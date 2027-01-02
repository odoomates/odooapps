Odoo Chatter Position
=====================

* Each user chooses where the chatter sits on a form, in My Preferences
* Automatic: Odoo's own choice, beside the form on wide screens and below it on
  narrower ones
* Below the form: always underneath, the form taking the whole width
* Beside the form: next to the form on laptop and desktop screens; phones and
  small tablets keep Odoo's layout

Installation
============

The module holds no Python code: install it as any module, or import it as a zip file from Apps > Import
Module (developer mode), without access to the server.

In a folder of your own modules, keep it next to at least one module with Python code: Odoo 20 skips an
addons folder that holds none. If it is your only module, import the zip file instead.

Updating from an older version
==============================

The field of the user that keeps the choice has a new name: ``om_chatter_position`` is now
``x_om_chatter_position``. The update removes the old field with its values, and every user is back to
Automatic. Users can choose again in My Preferences, or an administrator can carry the choices over:

#. **Before the update**, open Settings > Users, select all the users, then Actions > Export. Switch on
   "Updatable fields only", export the Chatter position field alone and keep the file.
#. Update the module.
#. In the file, rename the column ``om_chatter_position`` to ``x_om_chatter_position``.
#. In Settings > Users, import the file. Keep its ``id`` column: it matches each line with its user.
#. The users see their choice once they reload the page.

Without the file exported before the update, the old choices cannot be recovered.

Depends
=======
[web] and [mail] addons Odoo

Tech
====
* [XML] - Custom field, server action and view
* [JavaScript] - Form layout
* [SCSS] - Stylesheet
