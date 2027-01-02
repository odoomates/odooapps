=====================
Manufacturing Costing
=====================

The planned cost of each manufacturing order against its actual cost, and where
the difference comes from: component prices, component quantities, work center
time, hourly costs and by-products.

The reports only read. They change no order, no valuation, no journal entry and
no product cost.

Reports
=======

Manufacturing > Reporting > Production Costs:

* **Overview**: the key figures of the reports.
* **Cost Analysis**: planned and actual cost per product and order, the variance
  by cause, the planned and actual unit cost and the scrap. An order unfolds to
  its components, operations, extra cost and by-products.
* **Material Variance**: per component, planned and used quantity, planned and
  actual price, price variance and quantity variance.
* **Work Center Time**: planned and actual hours and hourly cost per work center
  and operation.
* **By-products**: quantity, cost share, cost and value in stock.
* **Scrap Cost**: what was scrapped on the orders, with the reason.
* **Unit Cost Trend**: the actual unit cost, the planned unit cost or their
  difference, per product by week, month or quarter.

Each report has filters, up to three levels of grouping, comparison with another
period, saved views, and export to PDF, Excel and CSV. Finished orders have a
**Cost Analysis** button which opens the report on that order.

The reports show finished orders, in the period of their end date.

What "planned" means
====================

When an order is confirmed, its plan is kept: the quantity to produce, the
quantity and cost of each component, the expected minutes and hourly cost of
each work order, the extra cost and the cost share of each by-product. The cost
of a component is the cost on its product at that moment.

* A later change of a cost, a bill of materials, an hourly cost or a quantity on
  the order does not change the plan. **Update BoM** after the confirmation does
  not change it either: the difference is shown as a variance.
* An order that is cancelled, set back to draft and confirmed again gets a new
  plan.
* A split order or a backorder keeps the plan of the order it comes from. Orders
  that are merged are planned again on the day of the merge.

The planned cost is then calculated for the quantity which was really produced:
10 planned and 8 produced gives the components of 8. The time of a work order is
its setup and cleanup time once, and its cycles rounded up to the next full
cycle, as for the expected duration.

Orders confirmed before the installation
----------------------------------------

* **Running orders**: the plan is made on the day of the installation, with the
  costs of that day.
* **Finished orders**: the plan is rebuilt from what the order still knows, and
  the report says so. Quantities and minutes are those on the order. The price
  is the cost on the product when the order was created, where Odoo has a
  history of it (products with a standard price). Otherwise the planned price is
  the actual one, so these orders have no price variance. The hourly cost is
  the actual one as well. A component added by hand cannot be told from a
  planned one.

How the variance is split
=========================

A positive variance is a cost above the plan, in red. For each component::

    quantity variance = (used quantity - planned quantity) x planned price
    price variance    = (actual price - planned price) x used quantity

For each operation::

    time variance        = (actual hours - planned hours) x planned hourly cost
    hourly cost variance = (actual hourly cost - planned hourly cost) x actual hours

The by-products take their share of the cost; what this share differs from the
plan is the by-product variance. The causes add up to the total variance.

* A component which was not planned has its whole cost in the quantity variance,
  and so has a planned component which was not used.
* An order closed without any quantity produced has no planned cost: all it cost
  is a variance.
* Quantities are compared in the unit of the product.

Actual cost
===========

The actual cost is the one of Odoo: the value of the components consumed, the
work center time at its hourly cost, and the extra cost, less the share of the
by-products.

* **Average cost and FIFO**: it is the value of the finished product in stock.
* **Standard price**: the finished product enters the stock at its standard
  price. The optional column **Not in Stock Value** shows the gap with the
  actual cost.
* A landed cost on the order is in the stock value and not in the actual cost,
  and shows in the same column.
* A component which belongs to somebody else (consignment) costs nothing.
* When the value of a component move is changed later, the actual cost follows.
* **Scrap** is not in the cost of a product in Odoo. It has its own column and
  its own report, and is not part of the variance.

Not included: subcontracted orders, and orders which are not finished.

Several companies and currencies
================================

The reports follow the companies selected at the top. The costs of a company
with another currency are converted to the currency of the current company, at
the rate of the day the order was finished.

Access
======

The reports, the plans and the button are for the Manufacturing administrators,
who can see the costs of the manufactured products in Odoo.

Credits
=======

Odoo Mates, odoomates@gmail.com
