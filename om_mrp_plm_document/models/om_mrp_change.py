from odoo import fields, models


class OmMrpChange(models.Model):
    _inherit = 'om.mrp.change'

    om_drawing_count = fields.Integer(related='new_bom_id.om_documents_count', string="Drawings")

    def action_om_drawings(self):
        self.ensure_one()
        return self.new_bom_id.action_open_om_documents()
