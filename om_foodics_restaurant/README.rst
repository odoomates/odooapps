==============================
Foodics Connector - Restaurant
==============================

Bridge between the Foodics Connector (``om_foodics``) and the Odoo restaurant
app (``pos_restaurant``), installed with them:

* the sections of each Foodics branch become restaurant floors of its point of
  sale, and their tables become tables with their seats;
* the imported dine-in orders keep their table and the number of guests;
  each order gets the Dine In, Takeout (pick up, drive thru) or Delivery
  preset of the restaurant app.

The Foodics IDs stay in the links of the app: the floors, tables and orders
remain when the app is uninstalled.

Credits
=======

Odoo Mates, odoomates@gmail.com
