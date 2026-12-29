from odoo import fields, models


class MrpRoutingWorkcenter(models.Model):
    _inherit = 'mrp.routing.workcenter'

    om_instructions = fields.Html(
        string='Operator Instructions', help="Shown to the operators on the Shop Floor screen.")
    om_step_ids = fields.One2many('om.mrp.operation.step', 'operation_id', string='Steps', copy=True)
