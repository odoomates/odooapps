==========================
Advanced Stock Reservation
==========================

Decides who gets the stock when several orders want the same products: holds
until a date, priority rules, shares in proportion, quantities kept back, and
reservations that can be moved from one order to another.

Features
========

* **Who holds the stock**: from the product, every order, hold and kept-back
  quantity on one screen, with the quantity on hand, reserved, held, kept back,
  free and missing. The same list for all products is a report.
* **Stock holds**: a quantity of a product, in a warehouse, for a customer,
  until a date. The quantity on hand and the reserved quantity do not change;
  what the others can reserve and the free quantity do. The next order of the
  customer takes it. When the date is over a scheduled action releases the
  stock and reserves it for the orders that wait.
* **Priority rules**: points per customer, customer tag, operation type,
  product category, star and promised date. The points of all the matching
  rules are added and the order with the most points is served first.
* **Short stock**, per warehouse: first come first served, by priority rules,
  or in proportion to the demand. Shares are whole units of the order, or full
  packagings where the category asks for them, and never more than the stock.
* **Kept-back quantities** per product and warehouse: that many units stay in
  stock for the chosen operation types, or for nobody without the right.
* **Move a reservation** to another order, or share a short product again, with
  a reason. Both transfers get a message. Picked, packed and done transfers are
  never changed.
* **Quantities entered by hand**, also with a barcode app: when a transfer takes
  stock that is held or kept back, the validation shows for whom, and offers to
  leave it or to take it with a reason.
* **Reservation log**, read-only: holds, releases, moves, shares and stock taken
  by hand, with the user and the reason.

Until a warehouse has a hold, a kept-back quantity or another way to share than
first come first served, its transfers reserve as before.

Usage
=====

* Product > Reservations, or Inventory > Operations > Reservations.
* Inventory > Configuration > Reservation Priority Rules and Kept-back
  Quantities. The way to share short stock is on the warehouse.
* Inventory > Configuration > Settings: how many days stock is held, and whether
  a transfer that takes held stock shows a warning or is blocked.
* The right "Move reservations and use kept-back stock" is needed to move and share
  reservations and to use kept-back quantities. Inventory administrators have
  it.

Limits
======

* Holds, rules and kept-back quantities concern what leaves the stock of a
  warehouse. Transfers inside the stock, and the next steps of a delivery in
  several steps, are not limited.
* A hold is for a product in a warehouse, not for a lot or a location.
* A kept-back quantity is a floor: an order that may use it takes from it only
  what it needs, and the same number stays kept back for the next orders.
* Stock kept back for some operations or channels only is still part of the free
  quantity of the product.
* Scripts and scheduled actions that validate transfers are not stopped; what
  they take is in the log.

Depends
=======
[stock] addons Odoo

Installation
============
- www.odoo.com/documentation/20.0/setup/install.html
- Install our custom addon

Credits
=======

Odoo Mates, odoomates@gmail.com
