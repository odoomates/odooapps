===========================
 Accounting Connector Base
===========================

The shared base of the Odoo Mates accounting connectors. One way to bring a
company from its old accounting system or ERP into Odoo: read, analyze, map,
check against the source, then post.

It is installed with a connector, such as the Tally Connector
(``om_tally_connector``), and adds no menu of its own.

What it holds
=============

* **Import record**: One import per company of the old system, with its Odoo
  company, its steps and its history of changes.
* **Reading in the background**: Big files are read piece by piece and saved as
  they go. A reading that stops goes on where it was, and shows its progress.
* **Staging**: What the source sends is kept apart until you import it. Read
  again, a record is updated, never doubled, and an older version never replaces
  a newer one.
* **Source ID registry**: Each source record stays linked to the Odoo record
  made from it, so importing again makes no duplicate, even after a rename.
* **Problems and log**: What to look at before importing, sorted by importance,
  with a link to the record; and a log of every step.
* **Opening entry**: Posted the day before the cut-over date, in its own
  journal, with the difference on the account you choose.
* **Trial balance check**: The balance of the old system next to what Odoo will
  hold, account by account, before anything is posted and again after.
* **Posting by batch**: Documents are posted in the background. One that fails
  is marked with its reason and does not stop the others.
* **Accounts and journals**: New accounts take the next free code of their type;
  journals are found by their code or made once.
* **Payments and bills**: A payment is reconciled with its bill when both are
  open on the same account; if it cannot be, the log says why.
* **Several currencies**: Amounts in another currency are kept as the old system
  had them, with no exchange entry added.

Planned (not available yet)
===========================

* **Matching with confidence**: A match chain you choose (tax number, e-mail,
  phone, name) with a score; never on the name alone.
* **Hybrid history**: Opening balances plus the documents of a date window you
  choose, per kind of document.
* **Sign-off report**: Counts, trial balance, open receivables and payables and
  tax totals, in one report to sign.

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

Credits
=======

Odoo Mates, odoomates@gmail.com
