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
  Linked orders are update only: their status and comments are updated and
  a cancellation in Magento cancels them (unless they have a posted invoice),
  but they are never confirmed, invoiced, paid, credited, returned or
  delivered automatically; a new Magento credit memo is noted on the order.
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

Setup
=====

1. In Magento, System > Extensions > Integrations: add an integration with API access to Sales, Catalog,
   Customers, Stores and (for the Multi-Source Inventory) Inventory, activate it, and copy its Access Token.
2. In Odoo, Magento > Configuration > Connect a Store: the address of the store, its store code and the token,
   then the settings (website, warehouse, journal, taxes, statuses, stock API) and the first imports.
3. Map the payment methods, shipping methods, order statuses, attributes and inventory sources in
   Magento > Configuration.

How it syncs
============

Magento Open Source sends no webhooks: Odoo reads the records changed since a cursor of its own per store
(``searchCriteria`` on ``updated_at``, page after page), the orders every 15 minutes, the products and
customers every day. Adobe Commerce webhooks, or an extension posting JSON, can also send the changes at once,
checked with the secret of the store. Both make the same deduplicated jobs.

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

See ``doc/index.rst`` for the configuration step by step and the FAQ.
