==================================
Preventive Maintenance - Inventory
==================================

Takes the spare parts of the maintenance requests from the stock. It is
installed by itself when Preventive Maintenance Plans and Inventory are both
there.

Features
========

* **Products on the plan and on the request**, next to parts without stock.
* **Availability and reservation** of the parts of a request.
* **Consumption** with normal stock moves, with lots and serial numbers.
* **Return** of the parts that were not used, to where they came from.
* **Cost of parts** per request and per equipment.

Usage
=====

On the request, under Spare Parts, enter the quantity used and press Consume
Parts, or set the request to done. What was reserved and not used is released
when the request is closed.

Limits
======

* Planned parts are never consumed by themselves, only the quantity entered.
* Only inventory users and equipment managers can take parts out of stock.
* The parts go to the location Maintenance, made the first time a part is used.
  The valuation entries are those of Odoo.

Depends
=======
[om_maintenance_plan, stock] addons Odoo

Installation
============
- www.odoo.com/documentation/20.0/setup/install.html
- Install our custom addon

Credits
=======

Odoo Mates, odoomates@gmail.com
