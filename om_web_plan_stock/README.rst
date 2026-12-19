===========================
Floor Plan View - Inventory
===========================

Warehouse floor plans for Odoo 20 Community, based on ``om_web_plan``.
Installs itself with Inventory.

* Inventory > Configuration > Floor Plans: upload the layout of each
  warehouse.
* Locations get a floor plan view: bins, zones and docks on the layout,
  coloured by fill level (empty, in stock, full) or by location type.
* Fill level: a location is full when its quantity on hand, sublocations
  included, reaches "Full at Quantity" (location form, Floor Plan section);
  without it a location is never full.
* The popover lists the products stored and their quantities.
* Inventory administrators place, move and resize the locations in Edit
  Plan.
