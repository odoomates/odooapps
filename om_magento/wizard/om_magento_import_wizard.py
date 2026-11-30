import re

from odoo import _, fields, models
from odoo.exceptions import UserError


class OmMagentoImportWizard(models.TransientModel):
    """ Import some orders or products of a store, by order number or SKU. """
    _name = 'om.magento.import.wizard'
    _description = 'Import from Magento by Number'

    store_id = fields.Many2one('om.magento.store', required=True, domain="[('state', '=', 'connected')]")
    kind = fields.Selection([('order', 'Orders'), ('product', 'Products')], required=True, default='order')
    references = fields.Text(required=True, help="Order numbers (000000123, #000000124…) or product SKUs, separated by "
                                                 "commas, spaces or new lines.")

    def _order_id(self, ref):
        """ The ID of the order numbered ``ref``. """
        store = self.store_id
        orders = list(store._mag_search('orders', [('increment_id', ref, 'eq')], fields='entity_id,increment_id'))
        if not orders:
            raise UserError(_("No order %(ref)s in %(store)s.", ref=ref, store=store.name))
        return orders[0]['entity_id']

    def action_import(self):
        self.ensure_one()
        store = self.store_id
        refs = [r.lstrip('#') for r in re.split(r'[\s,;]+', self.references or '') if r.lstrip('#')]
        if not refs:
            raise UserError(_("Enter at least one number."))
        jobs = self.env['om.connector.job']
        for ref in refs:
            if self.kind == 'order':
                mag_id = self._order_id(ref)
                jobs |= store._connector_enqueue('_connector_job_mag_import_order', {'id': mag_id},
                                                 model_name='sale.order', name=_("Order %(number)s", number=ref),
                                                 dedupe_key=f'order:{mag_id}')
            else:
                jobs |= store._connector_enqueue('_connector_job_mag_import_product', {'sku': ref, 'force': True},
                                                 model_name='om.magento.product.template',
                                                 name=_("Product %(sku)s", sku=ref), dedupe_key=f'sku:{ref}')
        jobs.action_run_now()
        failed = jobs.filtered(lambda j: j.state == 'failed')
        if failed:
            raise UserError('\n'.join(f'{j.name}: {j.error}' for j in failed))
        action = self.env['ir.actions.act_window']._for_xml_id('om_magento.om_magento_job_action')
        action['domain'] = [('id', 'in', jobs.ids)]
        action['context'] = {}
        return action
