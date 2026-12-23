from odoo import fields, models


class OmCostSheetOverhead(models.Model):
    _inherit = 'om.cost.sheet.overhead'

    base = fields.Selection(
        selection_add=[('bom', "Bill of Materials")], ondelete={'bom': lambda records: records.unlink()})
    from_bom = fields.Boolean(readonly=True)
