===========================================
 NetSuite Connector - Import from NetSuite
===========================================

What it does
============

Nothing yet: it has no code, menu or data of its own. It is the starting point
where the planned modules arrive.

Planned modules
===============

Not available yet; they come in this order of phases, adjusted to what users ask
for:

* Phase 1: NetSuite Connector Base (``om_netsuite_base``)
* Phase 1: NetSuite Connector Accounting (``om_netsuite_account``)
* Phase 2: NetSuite Connector Inventory (``om_netsuite_stock``)
* Phase 3: NetSuite Connector Sync (``om_netsuite_sync``)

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
