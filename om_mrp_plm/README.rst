=====================================
Engineering Changes and BoM Revisions
=====================================

A bill of materials gets revisions. A change is prepared on a copy, compared
with what is in use, approved, and put in use at once or on a date. The earlier
revisions stay readable, and every manufacturing order says which one it uses.

Configuration
=============

**Users** (Settings > Users, section Engineering Changes):

* *Engineer*: proposes changes, asks for the approvals and puts approved
  changes in use.
* *Administrator*: also sets who approves, and approves what no rule covers.
* Any manufacturing user can read the changes and the revisions, and approve
  when a rule names them.

**Change Approvers** (Manufacturing > Configuration): each line is an approval
that is needed, with its users. One of the users is enough. A line can be
limited to product categories (with the categories below them) and to a company.
All the lines that match a product are asked. With *Not by Who Prepared It*, the
people who prepared or edited the proposal cannot give that approval. Without
any matching line, an administrator of the engineering changes approves.

How it works
============

1. On a bill of materials, **Propose a Change**. The change has a copy of the
   bill of materials, the proposal. Nothing is produced, bought or planned with
   it.
2. Edit the proposal: components, quantities, units, variants, operations,
   times, by-products, and the other values of the form. The *Comparison* tab
   of the change lists every difference.
3. **Ask for Approval**. The approvers get an activity, and agree or refuse with
   a reason.
4. **Put in Use**, or set an effective date: a scheduled job does it on that day,
   in the time zone of the company. The job runs every hour.

The earlier revision is then archived and cannot be edited. **Revisions** on the
bill of materials lists them all, with **Compare** and **Bring Back**: the latter
starts a new change with the content of the earlier revision, which goes through
the same approvals and gets a new number.

Approvals hold for what was approved
====================================

* The proposal or the date is edited after the question: the change goes back to
  *In Preparation* and the approvals are asked again.
* The status and the approvals cannot be written, imported or duplicated.
* What is put in use is compared once more with what was approved.

Changes that cross each other
=============================

Two changes can be open on the same bill of materials; each shows the other.
When one of them is put in use, or the bill of materials in use is edited
directly, the other change says what is different and cannot go on until somebody
decides:

* **Start Again**: the proposal is made again from what is in use now.
* **Keep the Proposal**: with a reason, kept in the discussion. The comparison
  shows what the proposal undoes.

Nothing is merged automatically.

Orders
======

* Confirmed and running orders are never changed by a new revision.
* Draft orders keep the revision they were made with. The change lists them, and
  moves the ones you leave in the list to the revision in use. Their components
  and operations are made again: what was edited by hand on them is lost. The
  same button is on the draft order.
* New orders, replenishment and kits use the revision in use.
* Reordering rules, analytic accounts and quality control points that name the
  earlier revision follow to the new one.

Change control
==============

Without more settings, the manufacturing administrators can still edit a bill of
materials in use directly. Tick *Change Control* on a bill of materials
(Miscellaneous tab) to allow changes only through an engineering change. This
does not prevent somebody from creating another bill of materials for the same
product.

Where used
==========

**Where Used** on a bill of materials, on a change, or in the Products menu shows
the products that contain a product, through all levels, with the quantity at each
level and the open changes. A product is followed once, so bills of materials
that contain each other do not make it endless.

Good to know
============

* A bill of materials without any change stays as it is, without a revision
  number in its name.
* A kit that is on confirmed sales orders still to deliver or invoice cannot be
  replaced: Odoo refuses to archive its bill of materials. The change says so, and
  can be put in use when those orders are finished.
* The cost of the product is not computed again by a new revision. Use *Compute
  Price from BoM* as usual.
* A computed operation duration starts again from the last known average.
* The order of the component lines is not part of the comparison.
* Uninstalling removes the changes and the proposals. The revision in use stays
  active, the earlier ones stay archived, and orders keep theirs.

Credits
=======

Odoo Mates, odoomates@gmail.com
