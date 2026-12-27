================================
Kitchen Screen for Point of Sale
================================

Screens for the kitchen, the bar and the counter: the orders sent from the
Point of Sale appear at once on a tablet or a TV, and the waiter sees when they
are ready.

Features
========

* **A screen per kitchen**: the Points of Sale it serves, the product
  categories it shows, its stages and the minutes after which an order is late.
* **A card per order** with its number, waiter, notes, options, combo and the
  time since it was sent. It changes colour, then turns red when it is late.
* **Stages with one tap**: a dish, or the whole card. Undo the last tap, or
  bring a finished order back.
* **Live changes**: what is added is marked as new; what is reduced or
  cancelled is struck through until the kitchen has seen it.
* **Sound** for new orders, which can be muted.
* **Several tablets** on one screen follow each other.
* **Works without connection**: a tap shows at once, is kept on the device and
  is sent, in its order, when the connection is back. The cook is told which
  dishes were cancelled or changed on another tablet in the meantime.
* **Keyboard and bump bar**: move between orders and dishes, next stage, undo,
  bring back, dishes to make. Press ``?`` to see the keys.
* **Speed per day**: orders and dishes done, average time and slowest 5% until
  they are ready, late share, by hour, by stage and by product, next to the day
  before.
* **Ready message** in the Point of Sale, and the state of the kitchen in its
  list of orders.
* **Dishes to make**: the totals of all open orders, by category.

Configuration
=============

#. Open Point of Sale > Configuration > Kitchen Screens and create a screen:
   choose its Points of Sale and, if it does not show everything, its product
   categories.
#. Give your cooks the right Point of Sale Kitchen: Kitchen User. They do not
   need any other right of the Point of Sale.
#. Reload the Points of Sale that are already open.
#. For a bump bar with other keys, click a key field on the form of the screen
   and press the key.

Usage
=====

Open the Kitchen Screen app on the tablet and choose the screen. In a shop
without tables an order reaches the kitchen when it is paid.

The speed of the day is behind the chart button of the screen. Point of Sale
administrators find it over time in Reporting > Kitchen Speed and Kitchen Speed
by Stage.

Limits
======

* A product is shown only when it has a Point of Sale category.
* Each screen has its own progress: the bar does not see how far the kitchen is.
* The stages of a screen cannot be added, removed or reordered while it has open
  orders.
* Without connection no new order arrives, and finished orders, the speed of the
  day and the choice of another screen are not available. Undo works.
* When the login expired in the meantime, the taps wait until the same user is
  logged in again on that device. The login of somebody else does not send them.
* A tap waits for its own screen and user, and is not sent when it is older than
  6 hours.
* The page itself opens again without connection only when Odoo is reached over
  https and the screen was opened on that device before. Otherwise the taps wait
  until the page can be opened.
* The time of a dish starts when it is sent, or when its course is fired. An
  order wanted for a later time counts as done, without a time. Cancelled dishes,
  dishes cleared from the screen and dishes that were ready before this feature
  was installed are left out.
* Every card counts as one order: a second round of a table is a new card when
  the first one was served.

Installation
============
- www.odoo.com/documentation/20.0/setup/install.html
- Install our custom addon

Credits
=======

Odoo Mates, odoomates@gmail.com
