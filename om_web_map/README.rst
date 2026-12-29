========
Map View
========

A ``map`` view type for Odoo 20 Community. Each record with a contact
address becomes a pin on an OpenStreetMap map, next to a list of the records.

The module depends on ``web`` and ``base_geolocalize``. Small bridges add a
map to Contacts (``om_web_map_contacts``), Deliveries (``om_web_map_stock``)
and Field Service jobs (``om_web_map_field_service``); they install
themselves with their app.

Features
========

* Pins from the latitude and longitude of the contact of each record;
  records at the same place share one pin with a count.
* Pin popup with the address, the fields of the view and an Open button.
* Side list of the records: a click flies to the pin; hide or show it with
  the button of the control panel.
* Search, filters, favourites and the pager of the other views; the first
  group by gives the colour of the pins, with a legend.
* Route (``routing="1"``): pins numbered in the order of the records and a
  line between the stops. Straight lines by default; road routes when an
  OSRM server is set in Settings. No routing service is called without it.
* Records whose contact has no coordinates are counted. "Locate them" finds
  them with the geocoding service of the Geolocation setting: at once for up
  to three addresses, else in the background by the scheduled action
  "Map View: Locate Addresses", a few addresses per run, one at a time with
  a pause between calls. Addresses not found are reported.
* Settings: tile server and attribution (OpenStreetMap by default), routing
  server, addresses located per run.
* Phones: the map on top and the list below.

Arch reference
==============

.. code-block:: xml

    <record id="stock_picking_view_map" model="ir.ui.view">
        <field name="name">stock.picking.view.map</field>
        <field name="model">stock.picking</field>
        <field name="arch" type="xml">
            <map res_partner="partner_id" routing="1"
                 default_order="scheduled_date asc" panel_title="Transfers">
                <field name="scheduled_date"/>
                <field name="origin" string="Source"/>
                <field name="state"/>
            </map>
        </field>
    </record>

Attributes of ``<map>``:

* ``res_partner`` (required): many2one field to contacts giving the place
  of a record, or ``id`` on the contacts themselves.
* ``default_order``: order of the records, also the order of the route.
* ``routing``: ``1`` to number the pins and draw the route.
* ``hide_name``, ``hide_address``: ``1`` to hide the name of the records or
  the address of the place in the popup.
* ``panel_title``: title of the side list.
* ``limit``: records per page (80 by default).

Children: ``<field name="..." string="..."/>``, the fields shown in the popup.

Add the view to an action with an ``ir.actions.act_window.view`` record
(``view_mode`` ``map``) or with ``map`` in its ``view_mode``.

Privacy
=======

"Locate them" sends the addresses of the contacts to the geocoding service
(OpenStreetMap Nominatim by default, see Settings > Geolocation). Map images
are loaded by the browser from the tile server. Road routes send the
coordinates of the stops to the routing server only when one is set.

Credits
=======

Leaflet 1.9.4 (BSD 2-Clause, see ``static/lib/leaflet/LICENSE``). Map data
from OpenStreetMap contributors.
