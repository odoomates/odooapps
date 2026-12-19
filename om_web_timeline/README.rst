================================
Timeline View - Customer History
================================

Everything about one customer or vendor in one feed, newest first, from all
the installed apps, and a ``timeline`` view type for any model.

Customer history
================

Open a contact and click the **History** smart button: the quotations,
orders, invoices, payments, leads, tasks, emails and done activities of the
contact and of its child contacts, on a vertical line by date.

* Each event: date, app icon, title, amount, status badge and **Open**.
* Filter chips per source with their number of events, from and to dates,
  text search.
* Headers by day, month or year; the next events load while scrolling, or
  with **Load more**.
* Back from an opened document: the same filters and events.
* Every source is read with the rights of the user: a source he cannot read
  is left out, records of other companies too.

Sources
=======

*Settings > Technical > User Interface > Timeline Sources* (developer mode):
model, field to the contact (a path such as ``partner_id``), date field,
title, amount, currency and status fields, icon (a Material Symbols name such
as ``shopping_cart``), domain and company. The bridges below add their
sources; switch them off or add your own.

Built in: **Messages** (emails and comments on the contact, from it or sent
to it, internal notes for employees only) and **Done activities**.

* ``om_web_timeline_sale``: quotations and sales orders, timeline view on the
  sales orders
* ``om_web_timeline_purchase``: RFQs and purchase orders
* ``om_web_timeline_account``: invoices, bills, credit notes, payments
* ``om_web_timeline_crm``: leads and opportunities
* ``om_web_timeline_project``: tasks

Timeline view
=============

.. code-block:: xml

    <record id="sale_order_view_timeline" model="ir.ui.view">
        <field name="name">sale.order.view.timeline</field>
        <field name="model">sale.order</field>
        <field name="arch" type="xml">
            <timeline date="date_order" title="name" color="state" amount="amount_total"
                      icon="shopping_cart" scale="month" limit="40">
                <field name="partner_id"/>
                <field name="user_id"/>
            </timeline>
        </field>
    </record>

* ``date`` (required): stored date or datetime field, newest first.
* ``title``: field shown as the title, the name of the record by default.
* ``color``: selection, many2one, text or boolean field shown as a badge.
* ``amount``: number or amount field.
* ``icon``: Material Symbols name; ``scale``: ``day``, ``month`` (default) or
  ``year``; ``limit``: records per page (1 to 200).
* ``field`` children: shown on the cards (``name``, ``string``, ``widget``,
  ``invisible``).

Search filters, favorites and group by work as in other views: each group is a
section with its own feed.
