==============
Connector Base
==============

The common engine of the Odoo Mates connectors to shops and marketplaces (the Shopify, WooCommerce and
Magento Connectors, and the next ones). It has nothing to set up: the connectors that need it install it.

Features
========

* **Job queue**: every import, export and webhook of a connector is a job, run by the scheduled action
  *Connectors: run the jobs*. Two workers never run the same job (row locking).
* **Retries**: a job that fails leaves no change and is tried again after 2, 4, 8 minutes and more, up to its
  number of attempts; an error of the user (``UserError``) fails it at once. The connection gets told of the
  jobs that fail for good.
* **No duplicates**: the jobs of a connection with the same key make one job, with the newest data.
* **Mappings**: an abstract model links an external ID to an Odoo record, once per connection.
* **Order workflows**: confirm an imported order, create and post its invoice, register one or several
  payments, pay back its credit notes.
* **Link existing records**: a wizard links the customers, orders, invoices and credit notes already in Odoo to
  the shop (dry run first). Linked orders are update only: the connector updates their status and notes but
  never confirms them, creates, posts, resets or pays their invoices, credits, returns or delivers them.
* **Stock sent to the shops**: one service for every connector: the products whose stock moved since the last
  sending, the quantity of each store (free to use, on hand or forecasted) in its warehouse, or per location of
  the shop. Optionally the stock of kits (with Manufacturing): the number of kits their components make, sent
  again when a component moves.
* **Jobs Dashboard**: the jobs counted per connector, kind (orders, products, stock, customers, refunds) and
  status, for today, yesterday or this week; a click opens the jobs. Quick filters by kind in the Jobs list.
* **Problems**: the jobs failed for good, grouped by reason (unknown or unmapped product, missing tax, address
  problem, other), with the reference, a Fix button (the product mappings, the record or the connection) and
  Try Again.
* **Digest**: KPIs of all the connected shops in the KPI digest emails: revenue, orders, average order,
  deliveries done, on-time deliveries (%), late deliveries, cancelled orders and refunds.
* **Missing states**: optionally, a state (province, region) of an address of the shop that Odoo does not have
  is created in its country, once.
* **Fiscal position by origin**: optional rules (Settings > Technical > Connectors) choose the fiscal position of
  the orders of the shops by the country of their warehouse and of their delivery address, e.g. for the
  One-Stop Shop of the European Union. Off by default.
* **Secrets**: helpers to store access tokens and secrets encrypted (key: the ``om_connector_key`` option of
  the Odoo configuration file, else the secret of the database).
* **Webhooks and HTTP**: HMAC-SHA256 signatures checked in constant time, and HTTP calls that wait and try
  again on rate limits, server and network errors.

Jobs: Settings > Technical > Connectors > Jobs, and the menu of each connector. Done jobs are removed after
30 days (system parameter ``om_connector_base.job_keep_days``).

For developers
==============

* A connection inherits ``om.connector.backend.mixin`` and queues work with
  ``self._connector_enqueue('_connector_job_import_order', payload, dedupe_key='order:42')``; the method gets
  the job and reads ``job.payload`` and ``job.backend``.
* A mapping inherits ``om.connector.binding.mixin`` (``_connector_find``, ``_connector_bind``).
* ``RetryableJobError(message, delay=60)`` tries a job again later.
