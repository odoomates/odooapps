from odoo import api, fields, models
from odoo.fields import Command


class OmMrpWhereUsed(models.TransientModel):
    _name = 'om.mrp.where.used'
    _description = "Where Used"

    product_ids = fields.Many2many('product.product', string="Products", required=True)
    line_ids = fields.One2many('om.mrp.where.used.line', 'wizard_id')

    @api.model
    def _open_for(self, products):
        return self.create({'product_ids': [Command.set(products.ids)]}).action_search()

    def action_search(self):
        """ The list is made again at every search: it is the answer of now. """
        self.ensure_one()
        found = self.env['mrp.bom']._om_plm_where_used(self.product_ids)
        self.line_ids = [Command.clear(), *(Command.create({
            'sequence': index,
            'level': level,
            'bom_id': line.bom_id.id,
            'component_id': line.product_id.id,
            'quantity': line.product_qty,
            'uom_id': line.uom_id.id,
            'bom_quantity': line.bom_id.product_qty,
            'bom_uom_id': line.bom_id.uom_id.id,
            'made_ids': [Command.set(made.ids)],
        }) for index, (level, line, made) in enumerate(found))]
        action = self.env['ir.actions.act_window']._for_xml_id('om_mrp_plm.action_om_mrp_where_used_line')
        action['domain'] = [('wizard_id', '=', self.id)]
        names = self.product_ids[:3].mapped('display_name')
        action['display_name'] = self.env._(
            "Where Used: %s", ', '.join(names) + ('...' if len(self.product_ids) > 3 else ''))
        return action


class OmMrpWhereUsedLine(models.TransientModel):
    _name = 'om.mrp.where.used.line'
    _description = "Where Used Line"
    _order = 'sequence, id'

    wizard_id = fields.Many2one('om.mrp.where.used', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer()
    level = fields.Integer(help="1: the product is a component. 2: it is a component of a component, and so on.")
    bom_id = fields.Many2one('mrp.bom', string="Bill of Materials", ondelete='cascade')
    made_ids = fields.Many2many('product.product', string="Products Made")
    product_tmpl_id = fields.Many2one(related='bom_id.product_tmpl_id', string="Product")
    bom_type = fields.Selection(related='bom_id.type', string="BoM Type")
    component_id = fields.Many2one('product.product', ondelete='cascade')
    quantity = fields.Float(digits='Product Unit')
    uom_id = fields.Many2one('uom.uom', string="Unit")
    bom_quantity = fields.Float(string="For", digits='Product Unit')
    bom_uom_id = fields.Many2one('uom.uom', string="Unit Made")
    open_change_count = fields.Integer(related='bom_id.om_open_change_count', string="Open Changes")

    def action_open_bom(self):
        self.ensure_one()
        return self.bom_id._get_records_action(context={})
