============
Compare View
============

A ``compare`` view type for Odoo 20 Community: records side by side, one
column per record and one row per field, so that offers, products or contacts
are compared at a glance.

Select 2 to 6 records in any list view and choose **Compare** in its
**Actions** menu. Models without a compare view get one made from the fields of
their form view.

Features
========

* Rows grouped in sections, columns in the order of the selection.
* Differences highlighted; **Only differences** hides the rows where all the
  records have the same value.
* Pin a record as the reference: the values that differ from it are
  highlighted.
* Best value marked where the view asks for it (lowest price, earliest date,
  highest quantity...), amounts in other currencies converted to the currency
  of the company.
* Matrix sections from the lines of the records, e.g. the unit price of each
  product in each purchase order, the cheapest marked.
* Each column: image, name, open the record, remove it from the comparison,
  pin it as the reference.
* Values formatted like in list views: amounts with their currency, dates,
  selections, related records listed by name.
* Export of the comparison to Excel, with the differences and the best values
  coloured.
* Phones: the table scrolls sideways under the fixed column of the field
  names.
* Access rights respected: only the records and fields the user can read.

Arch reference
==============

.. code-block:: xml

    <record id="purchase_order_view_compare" model="ir.ui.view">
        <field name="name">purchase.order.compare</field>
        <field name="model">purchase.order</field>
        <field name="arch" type="xml">
            <compare string="Compare Purchase Orders" max="6" highlight="1">
                <field name="partner_id"/>
                <group string="Totals">
                    <field name="amount_total" best="min"/>
                </group>
                <group string="Products">
                    <matrix string="Unit price" field="order_line" row="product_id"
                            value="price_unit" aggregator="min" best="min" currency="currency_id"/>
                </group>
            </compare>
        </field>
    </record>

* ``compare``: ``string``, ``max`` (records compared at most, 2 to 10, 6 by
  default), ``highlight`` (0 to turn off the colours of the differences),
  ``image`` (image field shown in the column headers).
* ``field``: ``name``, ``string``, ``widget`` (formatter, e.g. ``monetary``),
  ``best`` (``min`` or ``max``, on number, amount and date fields).
* ``group``: a section, with ``string`` and ``name`` (for inherited views).
* ``matrix``: one row per value of ``row`` among the lines of the one2many or
  many2many field ``field``, one cell per record with the ``value`` of these
  lines (``aggregator``: ``sum``, ``min``, ``max`` or ``avg`` for numbers,
  other values are listed), ``currency`` (currency field of the lines) and
  ``best``.

Open the view from code with ``model.action_om_compare(ids)``.
