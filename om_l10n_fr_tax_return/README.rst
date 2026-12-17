=========================
France - CA3 Return Checks
=========================

This module extends the tax return workflow of Odoo Community with
consistency checks specific to the French 3310-CA3 VAT return.

It connects the tax return management module (``om_account_tax_return``)
with the French financial statements and CA3 report
(``om_l10n_fr_reports``).

VAT credit allocation
=====================

The module checks the consistency of the allocation of the available
VAT credit between the following CA3 boxes:

* Box 25: VAT credit available.
* Box 26: VAT refund requested.
* Box AA: VAT credit allocated to energy excise duties.
* Box 27: VAT credit carried forward to the next period.

The amounts allocated to boxes 26 and AA must not exceed the available
VAT credit in box 25.

When an inconsistency is detected, the tax return displays a warning
with the amount exceeding the available credit and the maximum
permitted allocation.

Correction actions
==================

The user can correct an invalid credit allocation directly from the
tax return.

The correction updates the corresponding adjustment rather than
creating a manual override of the calculated figure. This preserves
the calculation workflow and allows subsequent adjustments to be
checked again.

The remaining VAT credit in box 27 is recalculated accordingly.

Tax return validation
=====================

The credit allocation consistency checks are performed before:

* Marking the tax return as filed.
* Opening the tax closing wizard from the tax return.
* Executing the tax closing for a matching French CA3 tax return.

An inconsistent allocation must be corrected before proceeding.

Integration with the CA3 report
===============================

Together with ``om_l10n_fr_reports``, the module supports a consistent
workflow between the tax return, the dynamic CA3 report and the tax
closing.

The French CA3 report can reflect the adjustments of the corresponding
tax return. The tax closing uses the return figures when allocating
VAT refunds and credits to the appropriate accounts.

VAT credits carried forward to the next period are managed by
``om_account_tax_return``.

Scope and limitations
=====================

The module provides consistency checks and correction actions for
French CA3 VAT returns.

It does not:

* Submit VAT returns electronically to the French tax authorities.
* Submit VAT refund applications.
* Determine whether a VAT refund request meets all statutory
  eligibility requirements.

The user remains responsible for reviewing the return and complying
with the applicable French tax regulations.

Where
=====

Accounting > Tax Returns.

The checks are available for French CA3 tax returns and are integrated
into the existing tax return and tax closing workflow.

Dependencies
============

* ``om_account_tax_return``: tax return management, adjustments,
  validation workflow and carryovers.
* ``om_l10n_fr_reports``: French financial statements, CA3 report
  and French tax closing.

Installation
============

The module is automatically installed when both dependencies are
installed.

Credits
========

Authors
-------

* Joachim Buron Pilâtre
* Odoo Mates

Maintainers
-----------

* Odoo Mates, odoomates@gmail.com
* Joachim Buron Pilâtre, jbpilatre@gmail.com
