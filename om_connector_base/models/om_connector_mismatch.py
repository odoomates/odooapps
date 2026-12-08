from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from .om_connector_job import DEFAULT_KEEP_DAYS

MISMATCH_KINDS = [
    ('total', 'Total Difference'),
    ('product', 'Unknown Product'),
    ('tax', 'Tax Created'),
    ('workflow', 'Workflow Problem'),
    ('other', 'Other'),
]
# the mismatches noted before their order exists (its lines are being made), linked to it once created
PENDING_BUFFER = 'om_connector_mismatch_pending'


class OmConnectorMismatch(models.Model):
    """ Something to check that did not stop an import: the total of an order differs from the shop,
    a product of the shop unknown in Odoo took the product of unknown items, a tax was created from a
    rate of the shop, a step of the order workflow failed (the order is kept)… The import is done; the
    user checks the record, fixes what is needed and marks it as checked. """
    _name = 'om.connector.mismatch'
    _description = 'Connector Mismatch'
    _order = 'id desc'
    _rec_name = 'message'

    backend_model = fields.Char(string='Backend Model', required=True, index=True, readonly=True)
    backend_id = fields.Many2oneReference(string='Backend ID', model_field='backend_model', required=True,
                                          index=True, readonly=True)
    backend_name = fields.Char(string='Store', compute='_compute_backend', store=True, readonly=True)
    connector = fields.Char(compute='_compute_backend', store=True, readonly=True,
                            help="The kind of connection: Shopify, WooCommerce, Magento…")
    company_id = fields.Many2one('res.company', required=True, index=True, readonly=True,
                                 default=lambda self: self.env.company)
    kind = fields.Selection(MISMATCH_KINDS, required=True, default='other', index=True, readonly=True)
    message = fields.Text(required=True, readonly=True)
    order_id = fields.Many2one('sale.order', string='Order', index='btree_not_null', ondelete='cascade',
                               readonly=True)
    reference = fields.Char(string='Shop Reference', readonly=True,
                            help="The reference of the order in the shop, e.g. #1001.")
    sku = fields.Char(string='SKU', readonly=True)
    product_id = fields.Many2one('product.product', string='Product', readonly=True, ondelete='set null')
    job_id = fields.Many2one('om.connector.job', string='Job', index='btree_not_null', ondelete='set null',
                             readonly=True)
    checked = fields.Boolean(index=True, help="Looked at: nothing more to do.")

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(_("Mismatches are noted by the connectors only."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and set(vals) - {'checked'}:
            raise AccessError(_("A mismatch can only be marked as checked or not."))
        res = super().write(vals)
        if vals.get('checked'):
            # a total difference checked is accepted: the invoices of its order are posted again
            orders = self.filtered(lambda m: m.kind == 'total').order_id
            orders.sudo().filtered('connector_total_mismatch').connector_total_mismatch = False
        return res

    @api.depends('backend_model', 'backend_id')
    def _compute_backend(self):
        for mismatch in self:
            model = self.env.get(mismatch.backend_model) if mismatch.backend_model else None
            backend = model.browse(mismatch.backend_id).exists() if model is not None and mismatch.backend_id \
                else None
            mismatch.backend_name = backend.sudo().display_name if backend else False
            mismatch.connector = model._description if model is not None else mismatch.backend_model

    @api.model
    def _connector_add(self, backend, kind, message, order=None, sku=None, product=None, reference=None):
        """ Note a mismatch of ``backend`` (a connection), for ``order`` when given; without an order, it is
        linked to the next order created by the import (``_connector_link_pending``). Linked to the job
        running, if any. Gives the mismatch. """
        backend.ensure_one()
        job = self.env['om.connector.job']._connector_current_job()
        company = backend.company_id if 'company_id' in backend._fields and backend.company_id \
            else (order.company_id if order else self.env.company)
        mismatch = self.sudo().create({
            'backend_model': backend._name,
            'backend_id': backend.id,
            'company_id': company.id,
            'kind': kind if kind in dict(MISMATCH_KINDS) else 'other',
            'message': message,
            'order_id': order.id if order else False,
            'reference': reference or (order.client_order_ref if order else False) or False,
            'sku': sku or False,
            'product_id': product.id if product else False,
            'job_id': job.id or False,
        })
        if not order:
            self.env.cr.cache.setdefault(PENDING_BUFFER, []).append(mismatch.id)
        return mismatch

    @api.model
    def _connector_link_pending(self, order):
        """ The mismatches noted while the lines of ``order`` were made belong to it. """
        ids = self.env.cr.cache.pop(PENDING_BUFFER, [])
        job = self.env['om.connector.job']._connector_current_job()
        pending = self.sudo().browse(ids).exists().filtered(lambda m: not m.order_id and m.job_id == job)
        if pending:
            pending.write({'order_id': order.id, 'reference': order.client_order_ref or False})
        return pending

    def action_mark_checked(self):
        self.write({'checked': True})

    def action_mark_unchecked(self):
        self.write({'checked': False})

    def action_open_order(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'sale.order', 'res_id': self.order_id.id,
                'view_mode': 'form', 'views': [(False, 'form')]}

    @api.autovacuum
    def _gc_checked(self):
        """ The mismatches checked go after the retention of the jobs. """
        days = self.env['ir.config_parameter'].sudo().get_int('om_connector_base.job_keep_days') or DEFAULT_KEEP_DAYS
        self.sudo().search([('checked', '=', True), ('write_date', '<', fields.Datetime.now() - timedelta(days=days))],
                           limit=10000).unlink()


class OmConnectorJob(models.Model):
    _inherit = 'om.connector.job'

    mismatch_ids = fields.One2many('om.connector.mismatch', 'job_id', string='Mismatches', readonly=True)
    mismatch_count = fields.Integer(compute='_compute_mismatch_count')

    @api.depends('mismatch_ids')
    def _compute_mismatch_count(self):
        for job in self:
            job.mismatch_count = len(job.mismatch_ids)

    def action_open_mismatches(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_connector_base.om_connector_mismatch_action')
        action.update(domain=[('job_id', '=', self.id)], context={'search_default_unchecked': 0})
        return action


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    connector_mismatch_count = fields.Integer(compute='_compute_connector_mismatch_count')

    def _compute_connector_mismatch_count(self):
        counts = dict(self.env['om.connector.mismatch'].sudo()._read_group(
            [('order_id', 'in', self.ids)], ['order_id'], ['__count']))
        for order in self:
            order.connector_mismatch_count = counts.get(order._origin, 0)

    def action_open_connector_mismatches(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_connector_base.om_connector_mismatch_action')
        action.update(domain=[('order_id', '=', self.id)], context={'search_default_unchecked': 0})
        action['name'] = _("Mismatches of %(order)s", order=self.name)
        return action
