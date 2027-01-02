==================================
Advanced Stock Reservation - Sales
==================================

Holds the stock of a quotation until a date. Installed automatically with
Advanced Stock Reservation and Sales.

Features
========

* **Hold Stock** on a quotation: a dialog with what is needed, what is free and
  what to hold per line, and the date. Salespeople can hold the stock of their
  own quotations, without access to Inventory.
* **Confirmation**: the order reserves the held stock before any other order can
  take it, also when the operation type reserves by hand or later. What the
  order does not need is released.
* **The hold follows the quotation**: a lower quantity, another product or
  warehouse, a deleted line or a cancelled quotation give the stock back.
* **End of the hold**: after the date the stock is released and the quotation
  gets a message.
* **Sales teams** on the priority rules and on the kept-back quantities, and a
  minimum order value on the priority rules.
* The availability of a quotation line includes what is held for it, and leaves
  out what is kept back for another team.

Usage
=====

Open a quotation and use Hold Stock. Change Hold changes the quantities or the
date, or releases everything.

Limits
======

* Kits cannot be held: hold their components from Inventory.
* Stock is held for the quotation itself, not for its optional products.

Depends
=======
[sale_stock] addons Odoo, [om_stock_reservation] addons Odoo Mates

Installation
============
- www.odoo.com/documentation/20.0/setup/install.html
- Install our custom addon

Credits
=======

Odoo Mates, odoomates@gmail.com
