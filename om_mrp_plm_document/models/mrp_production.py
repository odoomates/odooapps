from odoo import fields, models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    om_drawing_count = fields.Integer(related='bom_id.om_documents_count', string="Drawings")

    def action_om_drawings(self):
        """ The drawings of the revision the order is made from, also when there is a newer one """
        self.ensure_one()
        return self.bom_id.action_open_om_documents()
