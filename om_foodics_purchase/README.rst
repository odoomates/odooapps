============================
Foodics Connector - Purchase
============================

Bridge between the Foodics inventory (``om_foodics_stock``) and Odoo Purchase,
installed with them:

* the Foodics suppliers become vendors (linked to the contact of the same e-mail
  or phone, else created with their code and contact person), with the price,
  minimum quantity and code of each of their items, per unit of the product;
* the Foodics purchase orders become Odoo purchase orders, once each: a pending
  one is a request for quotation, an approved one is confirmed, a declined one
  is cancelled, a draft is not imported. Quantities and costs of the order unit
  are converted to the unit of the product;
* what Foodics received is received in Odoo, only the part not received yet,
  dated when Foodics closed the order; once closed in Foodics, the rest is
  cancelled;
* a purchase made in Foodics without a purchase order becomes a confirmed
  purchase order, received at once; the receipts of the purchase orders are not
  moved twice;
* a mismatch is noted when the Odoo order differs from Foodics (additional
  costs, items not found);
* Switch to Odoo: "Bring the Purchase Orders" imports the open purchase orders,
  and the history from a chosen day. The daily sync is off by default.

The vendors and purchase orders remain when the app is uninstalled.

Credits
=======

Odoo Mates, odoomates@gmail.com
