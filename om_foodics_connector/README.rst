=============================
Foodics Connector - All Apps
=============================

Installs every app of the Foodics Connector at once:

* ``om_foodics``: the daily Foodics sales in Odoo Point of Sale, or the switch
  from Foodics to Odoo (menu, customers, balances, history, cutover day);
* ``om_foodics_restaurant``: sections and tables, table and guests on orders;
* ``om_foodics_hr``: staff as employees with point of sale access, cashiers;
* ``om_foodics_loyalty``: loyalty points, rewards and gift cards;
* ``om_foodics_stock``: inventory items, warehouses, stock moves, opening stock;
* ``om_foodics_mrp``: recipes as kits, consumed by the sales;
* ``om_foodics_purchase``: suppliers and purchase orders, received as in Foodics.

It also installs the Odoo apps they need: Point of Sale with restaurant,
employee login and loyalty, Inventory, Manufacturing and Purchase. To install
fewer apps, install ``om_foodics`` alone: each bridge comes with it when its Odoo
app is installed.

Credits
=======

Odoo Mates, odoomates@gmail.com
