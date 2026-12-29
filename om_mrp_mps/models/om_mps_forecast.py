from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .mps_tools import spread


class OmMpsForecast(models.Model):
    """ Demand expected between two dates. Other apps can fill it: see ``_set_forecast``. """
    _name = 'om.mps.forecast'
    _description = 'Demand Forecast'
    _order = 'date_from, id'
    _rec_name = 'product_id'
    _check_company_auto = True

    product_id = fields.Many2one(
        'product.product', required=True, index=True, ondelete='cascade', check_company=True,
        domain="[('type', '=', 'consu'), '|', ('is_storable', '=', True), ('is_kits', '=', True)]")
    warehouse_id = fields.Many2one(
        'stock.warehouse', required=True, index=True, ondelete='cascade',
        default=lambda self: self.env.user._get_default_warehouse_id())
    company_id = fields.Many2one(related='warehouse_id.company_id', store=True, index=True)
    date_from = fields.Date('From', required=True)
    date_to = fields.Date('To', required=True)
    quantity = fields.Float(
        digits='Product Unit', required=True,
        help="Deliveries to customers between these dates use it up: only the rest is planned on top of them.")
    uom_id = fields.Many2one(related='product_id.uom_id')

    _dates_order = models.Constraint('CHECK(date_from <= date_to)', 'A forecast ends on or after its first day.')
    _quantity_positive = models.Constraint('CHECK(quantity >= 0)', 'A forecast cannot be negative.')

    @api.constrains('product_id', 'warehouse_id', 'date_from', 'date_to')
    def _check_overlap(self):
        for forecast in self:
            if self.search_count([
                ('id', '!=', forecast.id),
                ('product_id', '=', forecast.product_id.id),
                ('warehouse_id', '=', forecast.warehouse_id.id),
                ('date_from', '<=', forecast.date_to),
                ('date_to', '>=', forecast.date_from),
            ], limit=1):
                raise ValidationError(self.env._(
                    "%(product)s already has a forecast in %(warehouse)s for a part of the days from %(start)s to "
                    "%(stop)s.", product=forecast.product_id.display_name, warehouse=forecast.warehouse_id.name,
                    start=forecast.date_from, stop=forecast.date_to))

    @api.model_create_multi
    def create(self, vals_list):
        forecasts = super().create(vals_list)
        forecasts.warehouse_id._om_mps_lock()
        return forecasts

    def write(self, vals):
        self.warehouse_id._om_mps_lock()
        return super().write(vals)

    @api.model
    def _set_forecast(self, product, warehouse, date_from, date_to, quantity):
        """ Replace what is expected between two dates. Forecasts that go beyond keep their share of the days
        outside. """
        warehouse._om_mps_lock()
        digits = self.env['decimal.precision'].precision_get('Product Unit')
        one_day = timedelta(days=1)
        vals_list = []
        others = self.search([
            ('product_id', '=', product.id), ('warehouse_id', '=', warehouse.id),
            ('date_from', '<=', date_to), ('date_to', '>=', date_from),
        ])
        for other in others:
            for start, stop in ((other.date_from, date_from - one_day), (date_to + one_day, other.date_to)):
                share = spread(other.quantity, other.date_from, other.date_to, start, stop, digits)
                if share:
                    vals_list.append({'date_from': start, 'date_to': stop, 'quantity': share})
        others.unlink()
        if quantity:
            vals_list.append({'date_from': date_from, 'date_to': date_to, 'quantity': quantity})
        return self.create([
            {**vals, 'product_id': product.id, 'warehouse_id': warehouse.id} for vals in vals_list])
