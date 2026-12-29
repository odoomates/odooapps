========================
Material Plan - Purchase
========================

Adds purchases and subcontracting to the Material Plan. Installed by itself when the
Material Plan and the Purchase app are there.

* Purchased products are suggested at the vendor Odoo would choose: the vendor of the
  reordering rule, the first vendor price, or the vendor of the last purchase.
* The lead time is the one of the vendor and the *Days to Purchase* of the company.
* Suggestions are in whole units of the vendor, and not under the minimum quantity of
  the vendor price. A minimum on the planned product takes its place.
* Requests for quotation count as coming in on their expected date, so they are not
  suggested again. Cancel them, and the need is back in the plan.
* A confirmed suggestion gives a request for quotation. Each quantity has its own line
  with its own date. The setting of the vendor for grouping requests is respected.
* When the vendor announces a later date, the plan shows the shortage until then, but
  does not order a second time.
* Vendors with one fixed day of the week get orders for the last such day before the
  need.
* For a subcontracted product, the components that your warehouse sends to the
  subcontractor are planned, already from the request for quotation on.

Credits
=======

Odoo Mates, odoomates@gmail.com
