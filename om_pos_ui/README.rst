====================
Point of Sale Themes
====================

8 looks, custom colours per POS.

Eight looks for the Odoo Point of Sale screens, set per point of sale:

* **Touch & Scan** (default): a point of sale of its own, made for touch
  screens and barcode scanners. Its own top bar, colours and line icons, large
  touch targets, a scan-ready bar, a banner and a flash in the cart for every
  scan, and an error banner with a tone for an unknown barcode.
* **Retail Dashboard**: a category sidebar with icons, a welcome banner, product
  cards with a check on what is in the cart, a cart with images, totals and
  discount, action tiles and a status bar.
* **Clean Retail**: a narrow violet icon sidebar and an action bar under the
  screen.
* **Dark Elegant**: Clean Retail in dark colours.
* **Big Touch**: big coloured category tiles, big product cards and a green
  **Pay Now** button.
* **Restaurant**: the tables of the floor next to the products, category tabs
  and a cart per table (restaurant points of sale).
* **Modern**: the same features in the Odoo colours, with standard sizes.

The looks built on Touch & Scan keep its touch sizes and scan feedback. All have
product cards with prices and stock, a category sidebar, favourite and
recent products, a clearer cart, a payment screen with quick cash notes, a dark
mode, a compact density and **custom colours per point of sale**. The Odoo
standard screens stay one setting away.

Works with Odoo Community and Enterprise. Free, LGPL-3.

Touch & Scan
============

* **Own top bar**: shop and session, the open orders, cash in and out, a large
  **Scan or search** bar, the network and sync state, a clock, the cashier and
  the **Close** button.
* **Scan ready**: the scanner icon pulses while key strokes go to the barcode
  reader (no text field has the focus); tap it to give the scanner the focus back.
* **Scan feedback**: every scan that adds or changes a line shows a banner with
  the image, name, quantity and price, and flashes the line in the cart. An
  unknown barcode shows a red banner and plays an error tone. Product, weight,
  price, quantity and GS1 barcodes go through the barcode reader of the point of
  sale as before.
* **Touch first**: 56 px touch targets and 72 px main buttons, a rail of large
  category tiles, large product cards, minus, quantity and plus on every cart line, and a large **Payment** button
  with the total.
* **Keypad on demand**: the keypad shows under the cart when a line is
  selected; a keypad button hides it, and the choice is kept on the device.
* **Payment**: large method tiles, a very large amount, quick cash notes, the
  change in large type, then the receipt screen with a large **New Order**
  button.
* Its own calm palette in light and dark, its own type scale; the cart is on
  the right, the products on the left. Checked at 1024 x 768, 1366 x 768,
  1440 x 900 and on phones.

Retail Dashboard, Clean Retail, Dark Elegant, Big Touch, Restaurant
===================================================================

* **Top bar**: the company logo (or the initial of the shop), the name of the
  point of sale, a wide product search (**Ctrl + K** puts the cursor in it),
  the connection, the time and date, and the cashier.
* **Category icons**: each POS category can have a line icon (field **POS
  Icon** on the category, more than thirty built in); without an icon, the
  category image, else a generic icon.
* **Welcome banner** over the products and a greeting card in the sidebar
  (Retail Dashboard, Clean Retail, Dark Elegant). The title and subtitle are
  settings; by default "Welcome to" the name of the point of sale and "Fast.
  Simple. Powerful.". Drawn by the module, no stock photos.
* **Cart**: Cart and Customer tabs (Retail Dashboard) or a title with
  **Clear**, lines with the product image, unit price, minus, quantity, plus and
  the line total, then subtotal, **discount** (with the rate), taxes and a large
  total.
* **Action tiles**: Customer, Note, **Discount** (one rate on every line, with
  the line discount setting of the point of sale), More. Clean
  Retail, Dark Elegant and Big Touch show them in a bar under the screen, with
  **Orders**.
* **Pay** button with the total (**Pay Now** in Big Touch).
* **Status bar** (Retail Dashboard): connection, sales and orders of the
  session on the device, **Switch User** and **Lock POS** (with Employee
  login) and full screen. Shortcuts to orders, customers and more under the sidebar.
* **Restaurant**: a rail with the tables of the floor (tap to open a table, a
  mark on tables with an order), the floor name (tap to switch floors), the
  current table, category tabs, one short row of the kitchen **Order**
  button, **Customer**, **Internal Note**, **Split Bill**, **Transfer** and
  **More** (bill, guests and discount are under More). The keypad stays
  closed so the cart shows more lines; it opens from the keypad button or when
  a line is tapped. Points of sale without the restaurant show the Retail
  Dashboard.
* The keypad stays one tap away (keypad button); the scan feedback of Touch &
  Scan works in every look. Phones get the top bar of categories and the cart
  on its own screen.

Product screen
==============

* **Product cards with prices**: the price the order will charge, with the
  pricelist and fiscal position of the order and the tax display of the POS.
* **Stock on hand** on storable products, in the stock location of the point
  of sale (with Inventory). Read when the session opens and lowered on the
  device after each sale; nothing is loaded when the option is off.
* Names on two lines, a star on favourites.
* **Category sidebar** with an **All** button and indented sub-categories, or
  a top bar of chips; a path (All > Parent > Category) for sub-categories.
* **Favourites and recent row**: favourite products and the products last sold
  on the device, one tap away from any category.

Cart
====

* **Customer chip** at the top of the cart: the customer and their phone or
  email, or a walk-in customer; tap it to choose a customer.
* **Minus, plus and remove buttons** on the selected line (on every line in
  Touch & Scan). They follow the same rules as the numpad (refunds, tips,
  access rights).
* A calm numpad: one colour, the active mode (Qty, %, Price) in the accent colour.

Payment screen
==============

* **Payment methods as large tiles**.
* **Quick cash notes**: the exact amount and the next amounts a customer is
  likely to hand over, from the bank notes of the currency (more than fifty
  currencies built in, a generic fallback for the others).
* **To pay and paid** under the amount, then the remaining amount or the
  change (shown as a positive amount), then the payment lines.
* **Order summary** beside them on desktop: the lines, taxes and total.

Look and feel
=============

* **Dark mode**: light, dark, or follow the device.
* **Custom colours**: a main colour, and optionally a background and a bar
  colour, per point of sale, on any look. The lighter and darker shades are
  derived from the main colour, and the text on it is white or near black,
  whichever reads better, so any colour stays readable. Buttons, selected
  items, the active category, the keypad mode, **Payment** and the scan state
  take the main colour; status colours (green, red), stock badges and product
  images keep theirs. The bar is the top bar, or the side bar of Clean Retail
  and the table rail of Restaurant. In dark mode only the main colour is used;
  the backgrounds stay dark. A few ready swatches and **Reset to the style's
  colours** are next to the colour pickers. The customer display and the
  receipt keep their colours.
* **Density**: comfortable, or compact for more products per screen.
* Larger touch targets on touch screens; checked on desktop, tablet and phone.
* The receipt screen and the dialogs follow the theme.

Configuration
=============

Point of Sale > Configuration > Point of Sale, open a point of sale, section
**POS Look & Feel**:

* **Look**: Touch & Scan, Retail Dashboard, Clean Retail, Dark Elegant, Big
  Touch, Restaurant, Modern, or Odoo standard (the stock screens, untouched).
  New points of sale start with Touch & Scan; points of sale that exist when
  the module is installed keep the Odoo standard screens until a look is
  chosen.
* **Welcome Banner**: on or off, title and subtitle (Retail Dashboard, Clean
  Retail, Dark Elegant).
* **Colors**: Light, Dark, Follow the device.
* **Custom Colors**: on or off, main, background and bar colours, ready
  swatches and a reset to the colours of the look.
* **Density**: Comfortable or Compact.
* **Category Position**: Sidebar or Top bar for Touch & Scan and Modern (phones always
  use the top bar); the other looks set their own.
* **Product Cards**: price, stock on hand, favourites and recent row.
* **Order and Payment**: line buttons, quick cash notes.

Category icons: Point of Sale > Configuration > PoS Product Categories, field
**POS Icon**.

Reload the Point of Sale after a change.

Notes
=====

* The restaurant floor plan and kitchen screens keep the Odoo look; the
  Restaurant look adds the table rail to the product screen.
* The module only adds styles and small template extensions; it does not change
  orders, payments, the barcode reader or the receipt layout.

Odoo 15
=======

The looks are built on the Odoo 15 Point of Sale screens, so a few things
differ from the later versions of the module:

* The settings are on the form of each point of sale (Point of Sale >
  Configuration > Point of Sale), section **POS Look & Feel**.
* The top bar keeps the Odoo 15 **Orders**, **Cash In/Out** and **Close**
  buttons; the restaurant floor button shows the floor and table.
* Restaurant: the kitchen **Order** button is the first action tile, and the
  **Payment** button shows the total as in the other looks.
* The **More** tile opens the Odoo 15 dialog of the action buttons.
* Product details open from the **Info** button of the cart.

Odoo Mates
==========

* Support: odoomates@gmail.com
* License: LGPL-3
