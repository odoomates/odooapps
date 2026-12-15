======================
Negative Stock Control
======================

Decides what happens when an operation takes more than the stock on hand:
allow it, warn, or block it. After the installation the policy is Warn.

Features
========

* **Policy** Allow, Warn or Block on the product, the product category, the
  location, the warehouse and the company. The first one found, in this order,
  is applied; categories and locations also look at their parents. The product
  form shows the policy applied and where it comes from.
* **Whole operation**: the stock left is compared per product, location, lot,
  package and owner once the whole transfer or batch is done, so the order of
  the lines does not matter.
* **Tolerance** per product, e.g. for liquids.
* **Dialog before the validation** of transfers and batches: the products
  missing, the stock in other places, and the choice to validate what is in
  stock (with a backorder), take the rest from another place, continue after a
  warning, or override a block with a reason.
* **Exceptions until a date**, for a product, a location or everything, e.g.
  for a go-live.
* **Negative stock log**, read-only: who, when, which document, how much was
  missing, what was decided and why.

Never blocked: receipts, inventory adjustments, operations that bring a
negative stock back up, the components of a subcontractor and the transfers of
the Point of Sale.

Usage
=====

Set the company policy in Inventory > Configuration > Settings. The log is in
Inventory > Reporting > Negative Stock Log, the exceptions in Inventory >
Configuration > Negative Stock Exceptions. Overriding a block needs the
right "Override negative stock", which Inventory administrators have.

Limits
======

* The dialog opens from the Validate buttons. Other operations, such as
  manufacturing orders and scrap, show a message when they are blocked and
  have no override: use an exception or another policy.
* Two users who take the last unit at the same moment are checked one after
  the other only when the policy is Block.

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
