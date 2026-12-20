==================================================
Barcode Scanning - Batch, Wave and Cluster Picking
==================================================

Picks several orders in one walk in the Barcode app. It is installed by itself
with the app when Batch, Wave and Cluster Transfers is on in the settings of
Inventory; the Batch Picking tile shows then.

* Scan a batch or a wave, or tap it in the list. The lines of all its orders
  are sorted by location, each with the number and colour of its order.
* Scan the products: the app finds the order the next unit is for. Tap an order
  to see its lines only, or to open it alone.
* Cluster picking (Inventory > Configuration > Operation Types, Barcode App):
  after each product, scan the box of its order. The first label scanned
  becomes the box of the order; a full box is followed by a new one.
* Validate: what is missing is shown per order, with a backorder or not for
  each one. Orders without any scan leave the batch and stay to do.
* Several users can pick one batch: a quantity changed by somebody else in the
  meantime is not overwritten.

Depends
=======
[om_stock_barcode] addons Odoo

Installation
============
- www.odoo.com/documentation/18.0/setup/install.html
- Install our custom addon

Credits
=======

Odoo Mates, odoomates@gmail.com
