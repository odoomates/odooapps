Odoo Mates Theme Lite
=====================

* The familiar plum and teal look of Odoo on the Community backend: plum
  buttons, teal links, white cards on a soft canvas, underlined fields, soft
  dropdowns, tinted status badges and boxed notebook tabs
* A home page listing every app as a tile; search that reaches menu items inside
  apps, best match first, typos forgiven
* Arrow keys, Enter and Escape on the home page; drag tiles into your own order;
  tiles are links, so middle-click opens an app in a new tab
* Dark mode for Community: Light, Dark or System (follows the device), per user
* A login page that matches the backend and follows the device, light or dark
* A home screen background and a favicon per company, in Settings > Theme
* An optional apps sidebar, per user (icons, or icons and names)
* A clearer chatter: messages, notes and field changes each with their own look;
  beside the form or below it, resizable, field changes can be hidden
* A full screen button on large dialogs, or full screen by default
* A refresh button next to the pager, list column widths that are remembered,
  list totals that stay in view, bigger tap targets on phones
* Theme colours per company in Settings > Theme: brand, primary, info, success,
  warning, danger and the apps sidebar; empty keeps the theme's own, Reset
  Colours brings them back, dark mode and button text follow on their own
* Auto refresh for lists and kanbans: double-click the refresh button and pick
  an interval; paused while the tab is hidden or you are editing or selecting.
  Server side, ``records._om_reload_views()`` (e.g. in an automated action)
  asks the open views of that model to reload
* Expand all groups and Collapse all groups in the Favorites menu of grouped
  lists and kanbans
* Edit in place: a list you may edit switches to inline editing and back from
  the Favorites menu
* No quick create, in Settings > Theme: many2one fields stop creating records
  from the typed name; Create and edit stays
* Translated into Arabic, Chinese (Simplified), Dutch, French, German, Italian,
  Portuguese (Brazil), Russian, Spanish and Turkish; right-to-left ready
* Nothing new is switched on by itself: an upgraded database looks and works
  as before until an option is used
* The launcher becomes the home page on install; uninstall gives it back

Depends
=======
[web], [mail], [base_setup] and [om_chatter_position] addons Odoo

Tech
====
* [Python] - Models
* [XML] - Odoo views
* [SCSS] - Variables and stylesheet
* [JavaScript] - OWL components

Installation
============
- www.odoo.com/documentation/15.0/setup/install.html
- Install our custom addon

Authors
-------
* Developer: Odoo Mates, odoomates@gmail.com
