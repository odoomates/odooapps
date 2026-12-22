===============================================
 Zoho Books Connector - Import from Zoho Books
===============================================

What it does
============

Nothing yet: it has no code, menu or data of its own. It is the starting point
where the planned modules arrive.

Planned modules
===============

Not available yet; they come in this order of phases, adjusted to what users ask
for:

* Phase 1: Zoho Books Connector Base (``om_zoho_books_base``)
* Phase 1: Zoho Books Connector Accounting (``om_zoho_books_account``)
* Phase 2: Zoho Books Connector Inventory (``om_zoho_books_stock``)
* Phase 3: Zoho Books Connector Sync (``om_zoho_books_sync``)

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
