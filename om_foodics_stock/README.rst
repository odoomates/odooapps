=============================
Foodics Connector - Inventory
=============================

Bridge between the Foodics Connector (``om_foodics``) and Odoo Inventory,
installed with them:

* the Foodics inventory categories and items: each item is linked to the Odoo
  product of the same SKU or barcode, else created as a product tracked in
  stock, in the Odoo unit of its Foodics storage unit (kg, gram, liter, piece...)
  with its fixed cost. A product of the menu made by the import that is also an
  inventory item becomes tracked in stock; a product of Odoo is never changed;
* the Foodics warehouses (central kitchens) are linked to the Odoo warehouse of
  the same name, else created; the branches use the warehouse of their point of
  sale;
* the closed Foodics inventory transactions become stock moves on their
  business day: transfers between branches (through the transit location),
  quantity adjustments and waste (with their reason), production and its
  consumption, returns to suppliers, and the consumption of the orders when the
  recipes are not kits in Odoo. The closed inventory counts become inventory
  adjustments of their variance. Each one is imported once;
* the stock levels are read from Foodics and set in Odoo only on request:
  "Bring the Opening Stock" of the switch, dated at the start of the cutover
  day (also the accounting entries), or the button "Set the Stock to the
  Foodics Levels" of a connector. The transactions posted before are inside
  the levels and are not imported again;
* the daily sync of the stock moves is off by default; operations and jobs of
  the connector engine, mismatches for unknown items or locations.

The Foodics IDs stay in the links of the app: the products, warehouses and
stock moves remain when the app is uninstalled.

Credits
=======

Odoo Mates, odoomates@gmail.com
