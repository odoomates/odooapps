from odoo import api, fields, models


class OmMagentoSource(models.Model):
    """ A source of the Multi-Source Inventory of Magento, and the Odoo warehouse or location whose
    stock it gets. """
    _name = 'om.magento.source'
    _description = 'Magento Inventory Source'
    _order = 'store_id, code'
    _check_company_auto = True

    name = fields.Char(readonly=True)
    code = fields.Char(required=True, help="The code of the source in Magento.")
    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    enabled = fields.Boolean(string='Enabled in Magento', readonly=True, default=True)
    warehouse_id = fields.Many2one('stock.warehouse', check_company=True,
                                   help="The warehouse whose stock this source gets. Empty: the source gets nothing.")
    location_id = fields.Many2one('stock.location', check_company=True, domain="[('usage', '=', 'internal')]",
                                  help="A location instead of a whole warehouse.")
    export_stock = fields.Boolean(string='Send Stock', default=True)

    _sql_constraints = [
        ('store_code_unique', 'unique (store_id, code)',
         "A source is listed once per store."),
    ]

    @api.model
    def _mag_sync(self, store, data):
        source = self.search([('store_id', '=', store.id), ('code', '=', data.get('source_code'))], limit=1)
        vals = {'name': data.get('name') or data.get('source_code'), 'enabled': bool(data.get('enabled', True))}
        if source:
            source.write(vals)
            return source
        return self.create({'store_id': store.id, 'code': data.get('source_code'), **vals})
