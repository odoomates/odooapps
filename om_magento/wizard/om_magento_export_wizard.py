from odoo import _, fields, models


class OmMagentoExportWizard(models.TransientModel):
    """ Export the selected Odoo products to Magento. """
    _name = 'om.magento.export.wizard'
    _description = 'Export Products to Magento'

    store_ids = fields.Many2many('om.magento.store', string='Stores', required=True,
                                 domain="[('state', '=', 'connected')]",
                                 default=lambda self: self.env['om.magento.store'].search(
                                     [('state', '=', 'connected')], limit=1))
    template_ids = fields.Many2many('product.template', string='Products', required=True,
                                    default=lambda self: self.env.context.get('active_ids'))
    images = fields.Boolean(string='Send the Images', default=True)

    def action_export(self):
        self.ensure_one()
        self.store_ids._mag_ensure_connected()
        count = 0
        for store in self.store_ids:
            for template in self.template_ids:
                store._mag_enqueue_export(template, images=self.images)
                count += 1
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'message': _("%(count)s export(s) queued: follow them in Magento > Jobs.", count=count),
                       'type': 'info', 'next': {'type': 'ir.actions.act_window_close'}},
        }
