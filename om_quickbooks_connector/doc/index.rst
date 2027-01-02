===============================================
 QuickBooks Connector - Import from QuickBooks
===============================================

What it does
============

Nothing yet: it has no code, menu or data of its own. It is the starting point
where the planned modules arrive.

Planned modules
===============

Not available yet; they come in this order of phases, adjusted to what users ask
for:

* Phase 1: QuickBooks Connector Base (``om_quickbooks_base``)
* Phase 1: QuickBooks Connector Accounting (``om_quickbooks_account``)
* Phase 2: QuickBooks Connector Inventory (``om_quickbooks_stock``)
* Phase 3: QuickBooks Desktop (``om_quickbooks_desktop``)
* Phase 3: QuickBooks Connector Sync (``om_quickbooks_sync``)

How the import will work
========================

#. **Connect**: Sign in to the source with a read-only user, or upload its
   export files.
#. **Analyze**: Counts per object and year, the data volume and a recommended
   strategy, before anything is imported.
#. **Choose**: Opening balances (recommended), opening balances plus recent
   history, or the full history.
#. **Check**: Trial balance, open receivables and payables, tax totals and stock
   compared with the source.
#. **Post and sign off**: Post in Odoo and export the reconciliation report for
   sign-off. Running again never duplicates.

Feedback
========

Tell us what you need first: comment on the pull request on GitHub or write to
odoomates@gmail.com.
