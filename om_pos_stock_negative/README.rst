======================================
Negative Stock Control - Point of Sale
======================================

The negative stock control in the Point of Sale screen. The server never
refuses an order that is paid and never stops the closing of a session.

Features
========

* **Policy per Point of Sale**: follow the products, or always allow, warn or
  block.
* **Stock on the product cards** and in the product information: what is on
  hand in the location of the Point of Sale, less the paid orders whose stock
  is updated at the closing. It can be hidden.
* **Check** when a product is added, when a quantity is raised and before the
  payment, with the other open orders counted. Kits are checked by their
  components. A warning shows a message; a block opens a dialog.
* **Manager override** of a block: the PIN of a manager when employees log in,
  else a user with the right to override. The name is kept on the order and in
  the negative stock log.
* **Offline** the sale goes on, with a message that the stock was not checked.
* **Log on the server** of the orders that went below the stock.

Usage
=====

Choose the policy of each Point of Sale in Point of Sale > Configuration >
Settings.

Limits
======

* The screen checks the quantity per product, not per lot.
* Refunds, services, orders shipped later and the lines of a settled sales
  order are not checked in the screen.

Depends
=======
[om_stock_negative] addon Odoo Mates, [point_of_sale] addon Odoo

Installation
============
- www.odoo.com/documentation/18.0/setup/install.html
- Install our custom addon

Credits
=======

Odoo Mates, odoomates@gmail.com
