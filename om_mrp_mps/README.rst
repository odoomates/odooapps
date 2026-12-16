=========================
Material Plan (MPS / MRP)
=========================

Shows by day, week or month what is needed of each product in a warehouse, what
is in stock, what already comes in, and what should be manufactured, purchased
or transferred, through all levels of the bills of materials. The orders are
made when you confirm them, never before.

Configuration
=============

* **Manufacturing > Configuration > Settings > Material Plan**: the period shown
  first and the number of periods, for each company.
* **Manufacturing > Planning > Material Plan > Add Products**: the products to
  plan. Their components follow by themselves.
* **Manufacturing > Products > Planned Products**: safety stock, minimum,
  multiple and production loss of a product. A component needs a line here only
  to get one of these values.

Manufacturing administrators plan and order. Manufacturing users can read the
plan.

How the plan is computed
========================

*Stock at the end of a period = stock before it - what leaves + what comes in +
what is to order.*

What leaves:

* deliveries to customers that are not done yet,
* components of manufacturing orders, also of draft ones,
* components of what the plan suggests to manufacture,
* transfers to other warehouses and other outgoing moves,
* the part of the forecast that is not ordered yet.

What comes in: receipts, transfers, manufacturing orders (also draft ones) and
by-products. Requests for quotation are added by the module *Material Plan -
Purchase*, which is installed by itself with the Purchase app.

**The forecast is used up by customer deliveries.** Deliveries dated within the
dates of a forecast, open or done, are taken off it, and only the rest is
planned, spread over the days that remain. With a forecast of 100 and orders of
30, the demand is 100; with orders of 120, it is 120. Components, transfers and
other outgoing goods do not use the forecast up, they come on top. A forecast
whose dates are over is not planned any more.

**Suggestions** appear where the stock falls under the safety stock at the end of
a period:

* for the first day since when the stock stays too low,
* with the minimum and the multiple of the planned product. Without a multiple,
  in whole units of the bill of materials,
* in the batch size of the bill of materials, when it has one,
* with more than needed when a production loss is set.

Without a safety stock on the planned product, the minimum of its reordering rule
is used.

**Lead times** are the ones Odoo uses for its reordering rules. A component is
needed when the production that uses it starts. An order that should have been made
before today is marked *Late* and is planned for the first day it can arrive. Needs
of past days are in the column *Late*.

A need that a coming receipt covers before a new order could arrive is not ordered
again. The plan shows the negative stock and the date of the next receipt.

Planning
========

* Open a product to type its **forecast**, or use *Planning > Demand Forecasts* to
  enter or import forecasts with other dates.
* Type another quantity **to order** in place of the suggestion. What is missing
  then moves to the next period. Empty the cell to go back to the suggestion.
* Click on a stock to see the documents behind it.
* **Order** lists what has to be ordered in the current period, and, if you ask,
  what can wait. Choose and confirm.

Before ordering, the plan is computed again. When a quantity is not the one on your
screen any more, because somebody else has ordered or a delivery was added, nothing
is ordered and you are asked to look again. What could not be ordered is listed with
its reason; the other orders are made.

The orders go through the routes and rules of Odoo. *Planning > Orders from the Plan*
lists them with their documents.

Good to know
============

* **Automatic reordering rules** keep their work: the plan shows what they will order
  and plans the components, but does not order these products itself. Set the rule to
  manual to order from the plan.
* **Make to order** components are ordered by Odoo together with their parent. They
  are shown with the parent and are not ordered a second time.
* **Kits** have a forecast, which is planned on what they contain.
* **Bills of materials that contain themselves** are named at the top of the plan. The
  other products are planned as usual.
* Only storable products are planned.
* The planned quantity of a by-product counts for its own product. When the two
  depend on each other, it counts once it is ordered.
* Each quantity is planned for one day, the first day of the shortage. A shorter period
  gives smaller and more exact orders.
* Warehouses are planned together, so a transfer between two of them is a need of the
  one that sends. Companies are planned apart.
* The capacity of the work centers is not checked.
* Uninstalling removes the forecasts, the settings and the list of orders made. The
  manufacturing orders, transfers and purchase orders stay.

Credits
=======

Odoo Mates, odoomates@gmail.com
