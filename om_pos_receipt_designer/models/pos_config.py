from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PosConfig(models.Model):
    _inherit = 'pos.config'

    om_receipt_layout_id = fields.Many2one(
        'om.pos.receipt.layout', string='Receipt Layout', ondelete='set null', check_company=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Design of the printed and emailed receipt. Empty: the standard Odoo receipt.")

    @api.constrains('om_receipt_layout_id', 'company_id')
    def _check_om_receipt_layout_company(self):
        # the point of sale does not check the companies of its fields itself
        for config in self:
            layout_company = config.om_receipt_layout_id.company_id
            if layout_company and layout_company != config.company_id:
                raise ValidationError(_(
                    "The receipt layout %(layout)s belongs to %(company)s, not to the company of %(pos)s.",
                    layout=config.om_receipt_layout_id.display_name, company=layout_company.display_name,
                    pos=config.display_name))

    def _om_receipt_pos_options(self, layout):
        options = layout._om_receipt_options() if layout else False
        if options:
            # html values reach the POS as plain strings and are marked as safe there
            options = {key: str(value) if hasattr(value, '__html__') else value for key, value in options.items()}
        return options
