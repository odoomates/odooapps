===============
Floor Plan View
===============

A ``plan`` view type for Odoo 20 Community. Upload a drawing of a
warehouse, a factory or a floor, and the records of a model become shapes
on it: bins on the warehouse layout, machines on the site plan, desks,
rooms or tables.

The module depends on ``web`` only. Small bridges add a plan to Inventory
locations (``om_web_plan_stock``) and Maintenance equipment
(``om_web_plan_maintenance``); they install themselves with their app.

Features
========

* Plans per model and per company, each with its background image (PNG,
  JPG, SVG, WEBP or GIF). Tabs switch between the plans of the model.
* Records drawn as rectangles or circles with their name inside, coloured
  by a selection, many2one or boolean field, with a legend. Several colour
  fields can be offered; the legend switches between them.
* Popover with the fields of the view and an Open button.
* Search, filters and favourites: the records of the plan that do not match
  are dimmed, or hidden with one click.
* Zoom with the wheel, the buttons or two fingers, pan by dragging the
  plan, fit to screen.
* Edit Plan (users allowed to change the records): drag a shape to move it,
  drag its handles to resize it, make it a circle or a rectangle, remove it
  from the plan. The "Not placed" panel lists the records of the search
  without a place: drag one onto the plan, or tap it then tap the plan on a
  tablet or a phone.
* Positions are kept in percent of the plan, so the shapes follow the size
  of the screen, and a new drawing of the same place keeps them where they
  are.

Configuration
=============

Each bridge adds a "Floor Plans" menu in the configuration of its app.
Administrators find all plans in Settings > Technical > User Interface >
Floor Plans (developer mode). Create a plan, upload the drawing, then click
"Open Plan" and "Edit Plan" to place the records.

Add a plan to your model
========================

Add the position fields to the model, then a view:

.. code-block:: python

    class Desk(models.Model):
        _name = 'x.desk'
        _inherit = ['x.desk', 'om.web.plan.mixin']

.. code-block:: xml

    <record id="desk_view_plan" model="ir.ui.view">
        <field name="name">x.desk.view.plan</field>
        <field name="model">x.desk</field>
        <field name="arch" type="xml">
            <plan color="state,team_id" color_map="free:success,taken:danger"
                  label="name" default_width="5" default_height="5">
                <field name="employee_id"/>
                <field name="state"/>
            </plan>
        </field>
    </record>

Attributes of ``<plan>``:

* ``color``: selection, many2one or boolean fields giving the colour of
  the shapes, separated by commas; the first one is used by default.
* ``color_map``: fixed colours, ``value:colour`` pairs separated by commas,
  the colour as ``#RRGGBB`` or one of ``primary``, ``success``, ``info``,
  ``warning``, ``danger``, ``muted``.
* ``label``: field written inside the shapes (the name by default).
* ``default_width``, ``default_height``: size of a newly placed record, in
  percent of the plan (8 by default).
* ``default_shape``: ``rectangle`` (default) or ``circle``.
* ``edit``: ``0`` to keep the plan read only.

Children: ``<field name="..." string="..."/>``, the fields shown in the
popover. Add the view to an action with ``plan`` in its ``view_mode`` or
with an ``ir.actions.act_window.view`` record.
