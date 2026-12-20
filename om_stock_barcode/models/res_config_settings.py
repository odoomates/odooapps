from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_barcode_sound = fields.Boolean(related='company_id.om_barcode_sound', readonly=False)
    om_barcode_camera = fields.Boolean(related='company_id.om_barcode_camera', readonly=False)
    om_barcode_count_blind = fields.Boolean(related='company_id.om_barcode_count_blind', readonly=False)
    om_barcode_count_recount = fields.Boolean(related='company_id.om_barcode_count_recount', readonly=False)
    om_barcode_count_tolerance = fields.Float(related='company_id.om_barcode_count_tolerance', readonly=False)
    om_barcode_count_approval = fields.Boolean(related='company_id.om_barcode_count_approval', readonly=False)
