===============================
Engineering Changes - Documents
===============================

The drawings of a bill of materials belong to its revisions. This module links
*Engineering Changes and BoM Revisions* with *Documents*, and is installed by
itself when both are there.

How it works
============

* **Drawings** on a bill of materials opens its documents, in a folder per bill of
  materials under *Bills of Materials*.
* A proposed change starts with a copy of the drawings. Replace, add or archive
  them on the proposal: the revision in use keeps its own.
* The comparison of the change lists the drawings that were added, removed,
  renamed or replaced.
* A drawing edited after the approvals were asked sends the change back to
  preparation, as an edit of the components does.
* The drawings of an earlier revision cannot be edited or removed.
* **Drawings** on a manufacturing order opens those of the revision the order
  uses, also when a newer one is in use.

Access
======

The drawings follow the access rights of Documents: a user needs the Documents
right to open them, and the right to edit the bill of materials to change them.

Uninstalling
============

The documents and their folders stay in Documents.

Credits
=======

Odoo Mates, odoomates@gmail.com
