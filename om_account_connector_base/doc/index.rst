===========================
 Accounting Connector Base
===========================

The shared base of the Odoo Mates accounting connectors. One way to bring a
company from its old accounting system or ERP into Odoo: read, analyze, map,
check against the source, then post.

How the import works
====================

#. **Connect**: Connect to the old system, or upload its export files.
#. **Analyze**: Read the data and see what is in it, and what needs a look,
   before anything is imported.
#. **Map**: Link accounts, partners and journals to those in Odoo, or have them
   made.
#. **Check**: Compare the trial balance of the old system with what Odoo will
   hold.
#. **Post**: Post the opening entry and the documents, then check the balances
   again.

For developers
==============

The models are abstract: a connector makes its own from them, with its own
tables.

* ``om.account.connector.import.mixin``: the import. Set ``_connector_source``,
  ``_connector_log_model`` and ``_connector_read_cron``, queue the reading with
  ``_connector_start_reading`` and read one step in ``_connector_read_step``.
* ``om.account.connector.staging.mixin``: a record read; ``_connector_stage`` writes a list
  of them without duplicates.
* ``om.account.connector.mapping.mixin``: source record to Odoo record;
  ``_connector_find`` and ``_connector_set``.
* ``om.account.connector.log.mixin`` and
  ``om.account.connector.problem.mixin``.
* ``om.account.connector.posting.mixin``: inherited by the import of the connector. Give
  the documents left in ``_connector_documents_to_post``, import one in
  ``_connector_post_document``, and return the entries made in
  ``_connector_moves``.
* ``om.account.connector.check.mixin``: a line of the trial balance check;
  ``_connector_store_check`` writes the lines.
