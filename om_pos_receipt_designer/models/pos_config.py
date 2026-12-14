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
            # html values reach the POS as plain strings
            options = {key: str(value) if hasattr(value, '__html__') else value for key, value in options.items()}
        return options

    def om_receipt_pos_data(self):
        """Receipt options of the point of sale, loaded by the point of sale with its data."""
        self.ensure_one()
        self.check_access_rights('read')
        self.check_access_rule('read')
        config_sudo = self.sudo()
        options = config_sudo._om_receipt_pos_options(config_sudo.om_receipt_layout_id)
        if not options:
            return {'options': False, 'company': False}
        # company address of the designs (the point of sale loads no address of the company)
        company = config_sudo.company_id
        return {
            'options': options,
            'company': {
                'street': company.street or False,
                'city': company.city or False,
                'state_code': company.state_id.code or False,
                'zip': company.zip or False,
                'base_url': config_sudo.get_base_url(),
            },
        }

    def action_om_design_receipt(self):
        self.ensure_one()
        layout = self.om_receipt_layout_id
        if not layout:
            layout = self.env['om.pos.receipt.layout'].create({
                'name': _("%(pos)s receipt", pos=self.name),
                'company_id': self.company_id.id,
            })
            self.om_receipt_layout_id = layout
        return {
            'type': 'ir.actions.act_window',
            'name': _("Receipt Designer"),
            'res_model': 'om.pos.receipt.layout',
            'res_id': layout.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_om_choose_design(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'om_receipt_gallery',
            'name': _("Choose a receipt design"),
            'target': 'new',
            'params': {'config_id': self.id},
            'context': {'dialog_size': 'extra-large'},
        }
