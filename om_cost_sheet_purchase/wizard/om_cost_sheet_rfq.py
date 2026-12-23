from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command


class OmCostSheetRfq(models.TransientModel):
    _name = 'om.cost.sheet.rfq'
    _description = "Requests for Quotation of a Cost Sheet"
    _check_company_auto = True

    sheet_id = fields.Many2one('om.cost.sheet', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='sheet_id.company_id')
    partner_ids = fields.Many2many(
        'res.partner', string="Suppliers", check_company=True, help="Each one gets its request for quotation.")
    line_ids = fields.Many2many(
        'om.cost.sheet.line', string="Lines", compute='_compute_line_ids', store=True, readonly=False, precompute=True,
        domain="[('sheet_id', '=', sheet_id), ('product_id', '!=', False)]")

    @api.depends('sheet_id')
    def _compute_line_ids(self):
        for wizard in self:
            wizard.line_ids = wizard.sheet_id.line_ids.filtered(
                lambda line: line.product_id and line.cost_type in ('material', 'subcontract'))

    def action_create(self):
        self.ensure_one()
        if not self.partner_ids or not self.line_ids:
            raise UserError(self.env._("Choose the suppliers and the lines, with a product."))
        if self.line_ids.sheet_id != self.sheet_id or not all(line.product_id for line in self.line_ids):
            raise UserError(self.env._("Choose lines of this cost sheet, with a product."))
        orders = self.env['purchase.order'].with_company(self.company_id).create(
            [self._prepare_order(partner) for partner in self.partner_ids])
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._("Requests for Quotation"),
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', orders.ids)],
        }
        if len(orders) == 1:
            action.update(view_mode='form', res_id=orders.id)
        return action

    def _prepare_order(self, partner):
        values = {
            'partner_id': partner.id,
            'company_id': self.company_id.id,
            'origin': self.sheet_id.name,
            'order_line': [Command.create(self._prepare_order_line(line)) for line in self.line_ids],
        }
        project = self._get_project()
        if project and 'project_id' in self.env['purchase.order']._fields:
            values['project_id'] = project.id
        return values

    def _prepare_order_line(self, line):
        values = {
            'product_id': line.product_id.id,
            'product_qty': line.total_quantity,
            'uom_id': line.product_uom_id.id,
            'om_cost_sheet_line_id': line.id,
        }
        project = self._get_project()
        if project and project.account_id:
            values['analytic_distribution'] = {str(project.account_id.id): 100}
        return values

    def _get_project(self):
        """ :return: the project of the cost sheet, when Cost Sheet for Projects is installed """
        return self.sheet_id.sudo()['project_id'] if 'project_id' in self.sheet_id._fields else self.env['base']
