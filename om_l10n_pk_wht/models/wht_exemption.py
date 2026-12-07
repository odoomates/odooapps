from odoo import api, fields, models
from odoo.exceptions import ValidationError


class OmL10nPkWhtExemption(models.Model):
    """A certificate of exemption from withholding, or of withholding at a reduced rate, given to a payee by the
    Commissioner (section 159 of the Income Tax Ordinance, 2001)."""
    _name = 'om.l10n.pk.wht.exemption'
    _description = 'Pakistan Withholding Exemption Certificate'
    _order = 'date_to desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Certificate No.', required=True)
    partner_id = fields.Many2one('res.partner', string='Payee', required=True, ondelete='cascade', index=True,
                                 domain="[('parent_id', '=', False)]")
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company,
                                 help="Empty: the certificate applies to the payments of every company.")
    section_id = fields.Many2one('om.l10n.pk.wht.section', string='Section',
                                 help="Empty: the certificate applies to every section.")
    date_from = fields.Date(string='Valid From')
    date_to = fields.Date(string='Valid To')
    tax_id = fields.Many2one(
        'account.tax', string='Reduced Rate Tax', check_company=True,
        domain="[('is_withholding_tax', '=', True), ('type_tax_use', '=', 'purchase')]",
        help="The withholding tax at the reduced rate of the certificate; empty for a full exemption.")
    exemption_code = fields.Char(help="The exemption code of the certificate printed on the withholding statement.")
    amount_limit = fields.Monetary(string='Limit', currency_field='currency_id',
                                   help="The amount of payments the certificate covers, when it says one (for "
                                        "information).")
    currency_id = fields.Many2one(related='company_id.currency_id')
    note = fields.Text()

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for record in self:
            if record.date_from and record.date_to and record.date_from > record.date_to:
                raise ValidationError(self.env._("The certificate %(name)s ends before it starts.", name=record.name))
