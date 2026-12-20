==============
Warehouse Desk
==============

A desktop screen for the warehouse (Inventory > Operations > Warehouse Desk),
on the same server methods as the Barcode app.

* Products: a grid with photo, on hand, reserved and free quantity in the
  chosen location, with search, category and in stock filters. The info button
  shows each location and lot, and the transfers that hold the goods.
* Quick transfer: choose the operation and the places, click or scan the
  products, choose the lots, validate. When the free stock is not enough, move
  what is free, move everything, or change the list.
* Receipts and deliveries come from their order: choose the open transfer of
  the purchase or the sale (search or scan its number), the quantities go on
  that transfer, and what is left stays as a backorder or is cancelled, as in
  Inventory. A product the order does not expect, or more than it expects, is
  asked first. "Without an order" is only for goods with no order, on purpose.
* Scanning: a location scanned before the products is where they are, after
  them it is where they go. An operation type or a transfer can be scanned too.
* Ready Transfers: select the complete ones and validate them together, each
  one on its own: one that fails, or that needs an answer, does not stop the
  others.
* Today: the transfers done and the stock adjusted since midnight, by everybody
  or only by the user.

Depends
=======
[om_stock_barcode] addons Odoo

Installation
============
- www.odoo.com/documentation/18.0/setup/install.html
- Install our custom addon

Credits
=======

Odoo Mates, odoomates@gmail.com
