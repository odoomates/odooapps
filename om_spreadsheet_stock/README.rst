==============================
Warehouse Operations Dashboard
==============================

This module adds the Warehouse Operations dashboard to the Logistics section of the Dashboards app:
what the warehouse has to do today, what is late or stuck, and how the work of the period went. Every
figure opens the records behind it.

Features
========

* Open work, as of now: to receive, to pick or move and to ship today, late transfers, transfers
  waiting for stock, open backorders and negative stock.
* Lots expiring in 30 days, when the expiration dates are enabled in the Inventory app.
* In the period: transfers and lines done, done on time, backorder rate and count accuracy.
* Transfers done by day and by user, on time rate by operation type, products by location.
* The most overdue transfers and the negative quantities, in two tables.
* Filters on the period (the last 30 days by default), the warehouse and the operation type.
* The figures add up the companies selected in the company switcher. Inventory users see the dashboard.
* A database without transfers yet shows a sample.

What the figures mean
=====================

Days are those of the time zone of the user. Draft and cancelled transfers are never counted.

To Receive, To Pick or Move, To Ship Today
    The open transfers (waiting or ready) scheduled for today, by type of operation: receipts, internal
    transfers (picking, packing, storage and others) and deliveries. Other types, such as dropshipping,
    are in the other figures only. "Late from before" are the late transfers of the same type.

Late Transfers
    The open transfers scheduled before today, or whose deadline was before today. A transfer due today
    is not late yet.

Waiting for Stock
    The open transfers with at least one product that is missing or only reserved in part. "Ready in
    part" are those that can already be shipped in part.

Open Backorders
    The open transfers created for the rest of another one.

Negative Stock
    The quantities below zero in the internal locations.

Lots Expiring in 30 Days
    The lots in stock whose expiration date is in the next 30 days or has passed.

Transfers Done
    The throughput: the transfers validated in the period, returns and each step of a receipt or
    delivery in several steps included. The lines are the products moved by them.

Done on Time
    The share of the transfers done on or before the day they were due. The due day is the deadline of
    the transfer, or its scheduled date when it has no deadline. Moving the scheduled date does not
    change the deadline, so a transfer with a deadline cannot be made on time that way. For a transfer
    without deadline, Odoo does not keep the first scheduled date in a form that can be compared: the
    last one is used.

Transfers Done by User
    The user who validated the transfer. For a transfer without a trace of it, its responsible.

Backorder Rate
    The share of the transfers done in the period that left a backorder.

Count Accuracy
    The share of the inventory adjustments of the period where the counted quantity was the recorded
    one. Each product, location and lot counted is one. Odoo records any change of the quantity on hand
    as an adjustment: the opening stock, the quantities changed by hand and the adjustments that were
    reverted count as differences. Scrap and relocations are not counts.

Products by Location
    The number of different products in stock in each internal location, for the ten first ones.

The filters
-----------

The period changes the figures of "In the period" and the three charts of transfers, not the open work,
which is always as of now. The warehouse changes every figure. The operation type changes the figures
of transfers; stock and counts belong to no operation type.

Installation
============

To install this module, you need to:

Download the module and add it to your Odoo addons folder. Afterward, log on to
your Odoo server and go to the Apps menu. Trigger the debug mode and update the
list by clicking on the "Update Apps List" link. Now install the module by
clicking on the install button.

Upgrade
============

To upgrade this module, you need to:

Download the module and add it to your Odoo addons folder. Restart the server
and log on to your Odoo server. Select the Apps menu and upgrade the module by
clicking on the upgrade button.

Configuration
=============

There is nothing to configure. Only the Inventory app is needed.

The dashboard is written by ``tools/build_dashboards.py``. After changing it there, run
``python3 om_spreadsheet_stock/tools/build_dashboards.py`` to write the files of ``data/files`` again.
The sample is exported from a database with data by ``tools/export_samples.py``, which needs Playwright.

Usage
=====

Go to Dashboards and pick Warehouse Operations. Click a number, or the one below it, to open its
records; click a bar of a chart or a line of a table to go to the transfers or the stock behind it.

On a phone the Dashboards app shows the figures and the charts, not the tables: the cards open the same
records.

Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>


Author & Maintainer
-------------------

This module is maintained by the Odoo Mates
