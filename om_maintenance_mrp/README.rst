======================================
Preventive Maintenance - Manufacturing
======================================

Links the equipment to its work center. It is installed by itself when
Preventive Maintenance Plans and Manufacturing are both there.

Features
========

* **Counters fed by the production**: the running time of the work center or
  the quantity made there. Time logs and quantities corrected later correct the
  counter as well. A reading typed by a person is always right, the automatic
  ones go on from it.
* **Planned maintenance takes the time of the work center**: Odoo plans the
  work orders around it. The time is given back when the request is moved,
  cancelled or done early.
* **Work orders at the same time** are counted on the request.
* **Maintenance from a blocked work center**: block it and request the
  maintenance in one step, with the reason and the description.

Usage
=====

Choose the work center on the equipment form, and under Counters what the
counter is read from. The counter starts at its last reading, or at 0 without
one: correct that first reading to what the machine shows.

Limits
======

* Work orders that are already planned are shown as a conflict and not moved.
* A work order may start before the maintenance and go on after it, as it does
  with closed hours.
* Only preventive requests take time by default, the others with the box Takes
  Work Center Time.
* Operators together on one work order count once. Two work orders at the same
  time on one work center add up.

Depends
=======
[om_maintenance_plan, mrp] addons Odoo

Installation
============
- www.odoo.com/documentation/20.0/setup/install.html
- Install our custom addon

Credits
=======

Odoo Mates, odoomates@gmail.com
