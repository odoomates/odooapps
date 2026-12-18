============================
Shop Floor for Manufacturing
============================

A full screen tablet app for the operators of each work centre, on top of the
manufacturing orders and work orders of Odoo 20.

Features
========

* **Work centre board**: choose a work centre once, the tablet remembers it.
  Its orders are shown as started, ready, to close or waiting; late ones in red.
* **Start, pause, finish**, with a running timer against the expected time.
* **Quantities**: produce less and make the rest later as a backorder, or close
  the order with what was made.
* **Components**: confirm the planned quantity with one tap, use more or less,
  scan lots and serial numbers; missing components are shown.
* **Finished lots and serial numbers**: scan, type or generate them.
* **Scrap** of components, with a reason.
* **Instructions and steps** on each operation of the bill of materials: text,
  picture, PDF; a step can ask for a tick, a number or a text before the work
  order can be finished.
* **Block a work centre** with a reason, and free it again.
* **Barcodes**: work orders, manufacturing orders, work centres, components,
  lots and serial numbers; with a scanner or the camera.
* **Labels and sheets** printed with the reports of Manufacturing.
* **Orders without work orders** on the same screen.
* **Several tablets**: the screens follow each other, and a change made on old
  numbers is refused.

Usage
=====

Open the Shop Floor app, or the Shop Floor button of a work centre. The steps
are on the operations of the bill of materials, page Steps; an order copies them
when it is confirmed. Required steps also hold the work order when it is
finished from its form.

A component lot must be in stock, unless the operation type allows creating
lots for components.

Depends
=======
[mrp], [barcodes] addons Odoo

Installation
============
- www.odoo.com/documentation/20.0/setup/install.html
- Install our custom addon

Credits
=======

Odoo Mates, odoomates@gmail.com
