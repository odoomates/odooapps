===========================
Foodics Connector - Recipes
===========================

Bridge between the Foodics inventory (``om_foodics_stock``) and Odoo
Manufacturing, installed with them:

* the recipe of each Foodics product and modifier option becomes an Odoo kit
  (bill of materials of type kit) of its ingredients, in the ingredient unit of
  Foodics when Odoo knows it (e.g. 150 g of a product stored in kg). The sales
  of the point of sale, also the imported ones, consume the ingredients; a
  return brings them back;
* the Foodics consumption of the orders is then not imported (it would count
  twice); the waste of the orders still is;
* a recipe changed in Foodics changes its kit; once the kit was used by a sale,
  a new kit replaces it and the old one is archived. A recipe without
  ingredients archives its kit. A bill of materials made in Odoo is kept, and
  noted as a mismatch;
* "Make Kits from the Recipes" can be turned off per Foodics account.

The kits remain when the app is uninstalled.

Credits
=======

Odoo Mates, odoomates@gmail.com
