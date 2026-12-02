===================
Magento 2 Connector
===================

Connects Magento 2 stores (Magento Open Source and Adobe Commerce 2.3 and 2.4) to
Odoo 20 through the Magento REST API: websites and store views, categories,
products both ways, customers, orders, cancellations, refunds, stock and
shipments. Every sync is a job that can be followed and tried again, on the
free Connector Base module (``om_connector_base``) shared with the Shopify and
WooCommerce connectors.

This module is in **beta**: your feedback and issue reports are welcome.

Features
========

* **Connection**: the address of the store, its store code and the access
  token of a Magento integration, stored encrypted. Or an admin user, whose
  token Odoo renews itself. A setup wizard takes you through the store, the
  settings and the first imports.
* **Websites and store views**: read from Magento, with their currency, weight
  unit and timezone. A store can be limited to one website.
* **Categories**: the category tree of Magento becomes product categories.
* **Product import**:

  * simple and virtual products
  * downloadable products, as services
  * configurable products: the children become the variants of one template,
    the configurable attributes Odoo attributes
  * bundle products: a service line in the orders, with their products
    delivered on lines of their own
  * grouped products: their products are linked one by one

  Products are linked by SKU (the Internal Reference of Odoo) or created.
* **Product export**: Odoo products sent to Magento from Actions > Export to
  Magento:

  * simple and virtual products, and configurable products with a child per
    variant, on the mapped attributes (missing options are made)
  * name, description, weight, stock, category, status and visibility
  * the main image in the media gallery, sent again only when it changes
* **Prices**: a base price from a price list, and a price per website from
  the price list of the website, sent every day or on demand.
* **Mapping**:

  * Magento attributes mapped to Odoo attributes
  * Magento attribute codes and order fields mapped to Odoo fields, one way or
    both
  * a CSV or Excel file to link catalogues whose SKUs differ
* **Customers**: registered customers with their default billing and shipping
  addresses; guests are found by email. With Adobe Commerce B2B, the company of
  a customer becomes a company contact.
* **Orders**:

  * configurable and bundle items, shipping, discounts and coupons
  * taxes of Magento (prices with or without taxes) or of Odoo, in the currency
    of the order, with the total checked
  * confirmed, invoiced and paid by a workflow, chosen by order rules (payment
    method, status, store view, shipping method)
* **After the sale**:

  * complete orders delivered in Odoo, and validated deliveries shipped in
    Magento with their tracking number (partial shipments too)
  * cancellations both ways
  * credit memos of Magento imported as paid credit notes, with an optional
    return
  * credit notes of Odoo sent as credit memos of Magento, offline or through
    the payment method, back to stock or not
  * optionally, offline invoices in Magento for the orders invoiced in Odoo
* **Stock**: sent every 15 minutes, only for the products that moved, to the
  stock items of Magento or to the sources of its Multi-Source Inventory, each
  source from its own warehouse or location. It can also be imported from
  Magento.
* **Webhooks**, optional: Adobe Commerce webhooks or an extension posting JSON.
* **Digest**: the Magento orders of the period in the KPI digest emails.
* **Link existing records**: when Odoo already has the customers, orders,
  invoices and credit notes (a migration from Magento), the store's Link
  Existing Records button matches them to Magento (customers by reference or
  email, orders by their Magento number, invoices and credit notes by number
  or total within their order), shows a dry run, and links only what matches
  one record once confirmed. Nothing else is created or changed; the imports
  then update the linked records instead of importing them again.
* **Customer reference and tags**: an optional prefix gives the imported
  customers the reference prefix + Magento ID (e.g. MAG-4273) and their
  addresses <reference>-CONTACT, -CONTACT-2…; optional tags are added to the
  customers the imports create or link.
* **Comments**: optionally, the comments of the orders, invoices and credit
  memos of Magento become internal notes, each once.

Requirements
============

* Odoo 20.0 Community or Enterprise, with Sales, Inventory and Delivery
  (installed with the module), and the free Connector Base module.
* Magento 2.3.0 or newer (2.3.x and 2.4.x), Open Source or Adobe Commerce,
  reachable over https. The Multi-Source Inventory needs its Inventory modules
  (bundled since 2.3.0); the companies need Adobe Commerce B2B.
* An integration in Magento with API access to the resources Odoo uses
  (Sales, Catalog, Customers, Stores, and Inventory for the Multi-Source
  Inventory).
* Magento 2.4.4 and newer accept an integration token as a bearer token only
  when Stores > Configuration > Services > OAuth > Consumer Settings > *Allow
  OAuth Access Tokens to be used as standalone Bearer tokens* is set to Yes.
* Magento 2.3.x accepts an integration token as a bearer token without any
  setting, and an admin user can connect (no two-factor authentication before
  2.4). Magento 2.4.3 and newer, and some 2.3.7 patch releases, read at most
  300 records per page: Odoo reads 100.

Installation
============

1. Download the module and Connector Base, and add them to your Odoo addons
   folder.
2. Log on to your Odoo server, go to the Apps menu, turn on the developer mode
   and click **Update Apps List**.
3. Search for *Magento 2 Connector* and click **Install**.

Configuration
=============

1. **Make an integration in Magento**

   In the Magento admin, open System > Extensions > Integrations and click Add
   New Integration. Give it a name, and on the API tab the resources Sales,
   Catalog, Customers, Stores and (for the Multi-Source Inventory) Inventory.
   Save it, click Activate, then Allow, and copy the **Access Token**.

2. **Connect the store**

   In Odoo, open Magento > Configuration > Connect a Store. Enter the address
   of the store (for example ``https://shop.example.com``), the store code and
   the access token, then click Connect. The store code is the store view in the
   address of the API: ``all`` for the values of every store view (the
   default), or the code of a store view such as ``default``.

3. **Settings**

   * **Website**: only the orders, products and customers of this website.
     Empty: all of them.
   * **Warehouse**: the warehouse of the orders, and the one whose stock is sent.
   * **Payment journal**: where the payments of the paid orders are registered.
   * **Taxes**: the rates of Magento (with *Prices Include Taxes* set as the
     Catalog Prices setting of Magento), or the taxes of Odoo.
   * **Statuses to import**: Pending, Processing and Complete by default.
     Pending Payment orders are not paid yet.
   * **Stock API**: the stock items of Magento for a single stock, or the
     inventory sources of its Multi-Source Inventory.

4. **First imports**

   Choose what to import first: the products (with their categories), the
   customers, the orders since a date, and the stock to send. Everything runs
   as jobs: follow them in Magento > Operations > Jobs.

5. **Mappings**, in Magento > Configuration

   * **Payment Methods**: the workflow of the orders paid with each method. A
     new method gets the default workflow of the store.
   * **Shipping Methods**: the Odoo carrier of each shipping method, and the
     Magento carrier code of the tracking numbers sent with the shipments.
   * **Order Statuses**: add your custom statuses with the state they belong to.
   * **Order Rules**: a workflow and a warehouse by payment method, status,
     store view or shipping method.
   * **Attributes**: the Magento attribute of each Odoo attribute, for the
     export of products with variants. The attributes must be in the attribute
     set of the store.
   * **Field Mapping**: Magento attribute codes or order fields copied to Odoo
     fields.
   * **Inventory Sources**: import them from the store (Stock & Delivery tab),
     and give each source the warehouse or location whose stock it gets.

6. **Prices per website**

   On the Websites tab of the store, give each website a price list, and click
   Send Prices (or tick *Send Prices Every Day*). A price per website needs the
   catalog price scope Website in Magento.

7. **Scheduled actions**

   The orders are fetched every 15 minutes, the stock is sent every 15 minutes,
   the products and customers are fetched every day, and the prices are sent
   every day. Each can be turned off on the store, and the scheduled actions
   are in Settings > Technical > Scheduled Actions.

How the polling works
=====================

Magento Open Source sends no webhooks. Odoo asks Magento for the records
changed since the last time instead:

* the list endpoints are read with ``searchCriteria`` on ``updated_at`` (at or
  after the cursor), oldest first, page after page;
* the pages are counted from ``total_count``, as Magento gives the last page
  again for a page past the end;
* each store keeps a cursor for the orders, the products and the customers,
  shown on the store. Set it back to read older changes again;
* each record becomes a job. A record seen twice makes one job, and a failed
  job is tried again after 2, 4, 8 minutes and more.

Webhooks (optional)
===================

With Adobe Commerce webhooks, or an extension of Magento that posts JSON, the
changes also come at once:

1. On the Connection tab of the store, tick *Receive Webhooks* and copy the
   Webhook Address and the secret.
2. Post the order, product or customer to that address, as JSON (for example
   ``{"data": {"order": {"entity_id": 42}}}``). An invoice, shipment or credit
   memo with an ``order_id`` names its order.
3. Sign it with an HMAC-SHA256 of the body, made with the secret, in the header
   ``X-Om-Webhook-Signature`` (base64 or hex), or send the secret itself in the
   header ``X-Om-Webhook-Token`` (a custom header of Adobe Commerce webhooks).

Odoo answers ``{"op": "success"}`` and queues the same job as the polling,
which keeps running to catch what a webhook missed.

What is supported
=================

* Magento 2.3.0 and newer (2.3.x, 2.4.x) Open Source and Adobe Commerce,
  through the REST API.
* Simple, virtual, downloadable, configurable, bundle and grouped products.
* Several stores, in one or several companies; one website per store if you
  want.

Not supported yet:

* Magento 1.
* Shared catalogs, negotiable quotes and requisition lists of Adobe Commerce
  B2B.
* Tier prices, special prices and customer groups.
* Gallery images beyond the main one, and the import of images.
* Assigning the exported attributes to an attribute set.

Frequently asked questions
==========================

**Magento refuses the token. Why?**

Magento 2.4.4 and newer refuse an integration token as a bearer token until
Stores > Configuration > Services > OAuth > Consumer Settings > *Allow OAuth
Access Tokens to be used as standalone Bearer tokens* is Yes. Check also that
the integration is active and has the resources Odoo uses: the error message on
the store names the missing one.

**Can I connect with an admin user?**

Yes: choose Admin User on the Connection tab. It is not possible while the
two-factor authentication of the admin is on; use an integration then.

**An order is missing. What do I do?**

Import it by its number from Magento > Operations > Import by Number, or set
the cursor of the orders back on the store.

**Why is a product not imported?**

A simple product that is not visible individually is the child of a
configurable product: it comes with its configurable product, or with the first
order of it. The note on the job of each product says why it was skipped.

**Is a credit note sent back to Magento twice?**

No. The credit memos imported from Magento are never sent back, and a credit
memo made from Odoo is not imported again.

**Does it work with the Shopify and WooCommerce connectors?**

Yes: they run on the same Connector Base, side by side.

Support
=======

Report issues to odoomates@gmail.com, or open an issue on
https://github.com/odoomates/odooapps

Credits
=======

Author & Maintainer
-------------------

This module is maintained by the Odoo Mates, Niyas Raphy

* YouTube: https://www.youtube.com/c/OdooMates
* Email: odoomates@gmail.com
