from odoo import api, fields, models
from odoo.exceptions import UserError


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    om_count_list_id = fields.Many2one(
        'om.stock.count.list', string="Count List", index='btree_not_null', ondelete='set null', readonly=True)
    om_count_status = fields.Selection([
        ('recount', "To Count Again"),
        ('recounted', "Counted Again"),
        ('submitted', "To Approve"),
    ], string="Count Status", readonly=True)
    om_count_first_quantity = fields.Float(
        string="First Count", digits='Product Unit', readonly=True,
        help="What was counted first, when the line had to be counted again.")

    def unlink(self):
        count_lists = self.sudo().om_count_list_id
        res = super().unlink()
        count_lists._close_without_lines()
        return res

    @api.model
    def _quant_tasks(self):
        res = super()._quant_tasks()
        # merging the lines of the same stock deletes some of them in SQL, without unlink
        self.env['om.stock.count.list'].sudo().search([('state', '=', 'open')])._close_without_lines()
        return res

    def action_clear_inventory_quantity(self):
        res = super().action_clear_inventory_quantity()
        self.filtered(lambda quant: quant.om_count_status or quant.om_count_first_quantity).write({
            'om_count_status': False, 'om_count_first_quantity': 0.0})
        return res

    def _apply_inventory(self, date=None):
        self._om_check_count_approval()
        applied = {
            count_list: (quants, len(quants), len(quants.filtered('inventory_diff_quantity')))
            for count_list, quants in self.grouped('om_count_list_id').items() if count_list
        }
        res = super()._apply_inventory(date)
        for count_list, (quants, lines, differences) in applied.items():
            quants.exists().write({'om_count_list_id': False})
            count_list.sudo()._register_applied(lines, differences)
        return res

    def _om_check_count_approval(self):
        """ With approval, an adjustment is applied only by a user who approves counts, from any screen. """
        if self.env.su or self.env.user.has_group('om_stock_barcode.group_om_count_approve'):
            return
        if any(company.om_barcode_count_approval for company in self.company_id):
            raise UserError(self.env._(
                "Inventory counts need an approval in this company: send the count for approval in the Barcode app."))
