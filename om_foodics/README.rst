==================================================
Foodics Connector and Switch to Odoo Point of Sale
==================================================

Connects a Foodics business to Odoo 18 through the Foodics API v5. Two ways of
use, in one app:

* **Connector**: the restaurant keeps selling on Foodics. Every closed business
  day of each branch comes into Odoo Point of Sale, so stock, accounting and
  reports run on the standard Odoo flow.
* **Switch**: the restaurant moves from Foodics to Odoo Point of Sale. The menu,
  the customers, their house account balances and the sales history come once,
  then the last sales on the cutover day, and the connection is closed. The app
  can then be uninstalled: every record it made stays.

Data only comes from Foodics into Odoo; nothing is sent to Foodics.

Features
========

* Connection with an access token or Connect with Foodics (OAuth), live or
  sandbox; the token and the client secret are stored encrypted.
* Branches become points of sale, each with its warehouse and its own cash
  method and journal; payment methods are mapped (cash, bank, house account on
  the customer account).
* Menu: categories, products and modifier options (linked by SKU or barcode, or
  created), combos as Odoo combo products, charges, taxes and tax groups,
  branch prices as a pricelist per branch.
* Customers with phone, e-mail, delivery addresses and house account balances.
* Sales: closed orders and returns, in one POS session per branch and business
  day or per Foodics till. Sessions, closing entries and payments are dated on
  the business day. Returns are
  refunds linked to the original lines; void lines and orders are left out;
  discounts, charges, tips and rounding follow the Foodics amounts.
* Till counts: the session closing takes the cash counted in the Foodics tills
  (its till, or all the tills of the branch and day) and posts the difference
  as the cash difference of the session; without till counts, the cash counted
  is what Odoo expects.
* Webhooks (off by default): Foodics calls a secret address of the account when
  an order, a customer or the menu changes; the business day of the order, the
  customer or the menu is queued at once. A webhook only queues a job.
* Business days: Foodics against Odoo totals per branch and day, import a day
  again, mismatch list, jobs with retries and the data received.
* Switch steps: menu, customers, opening balances entry, history as daily
  summaries and/or full orders, final catch-up, totals check, switch report
  (kept on the company), then the account is read only.

The Foodics IDs are kept only in the link tables of the app, never on standard
records, so uninstalling it leaves products, contacts, points of sale,
sessions, orders and entries as they are.

Bridges, installed by themselves with the Odoo app they link:

* **Foodics Connector - Restaurant** (``om_foodics_restaurant``): floors,
  tables and guests;
* **Foodics Connector - Staff** (``om_foodics_hr``): Foodics users as
  employees, point of sale access per branch, cashier on orders and tills;
* **Foodics Connector - Loyalty and Gift Cards** (``om_foodics_loyalty``):
  loyalty points, unused rewards and gift card balances as Odoo cards.
* **Foodics Connector - Inventory** (``om_foodics_stock``): inventory items as
  stock products, warehouses, transfers, waste, production and counts as stock
  moves, the opening stock on the cutover day;
* **Foodics Connector - Recipes** (``om_foodics_mrp``): recipes as kits, so the
  sales consume the ingredients;
* **Foodics Connector - Purchase** (``om_foodics_purchase``): suppliers as
  vendors with their prices, purchase orders received as in Foodics.

**Foodics Connector - All Apps** (``om_foodics_connector``) installs them all.

Usage
=====

#. Foodics > Accounts > New: paste the access token (or set the client ID and
   secret of your Foodics app and use Connect with Foodics), then Test the
   Connection.
#. Create the missing points of sale and payment methods, import the menu and
   the customers.
#. Connector: set the first day to import and turn the daily sales sync on.
   Switch: set the mode to Switch and follow the steps of the Switch to Odoo
   tab.

Credits
=======

Odoo Mates, odoomates@gmail.com
