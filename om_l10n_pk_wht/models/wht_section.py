from odoo import fields, models


class OmL10nPkWhtSection(models.Model):
    """A withholding section of the Income Tax Ordinance, 2001 with its rates for the persons on the Active Taxpayers
    List (ATL) and for the others, and its payment code in IRIS."""
    _name = 'om.l10n.pk.wht.section'
    _description = 'Pakistan Withholding Tax Section'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    name = fields.Char(required=True, translate=True)
    code = fields.Char(string='Section', required=True, help="The section of the Income Tax Ordinance, e.g. 153(1)(a).")
    payment_code = fields.Char(
        help="The income tax payment code of the section in IRIS (8 digits), printed on the payment slip and on the "
             "withholding statement.")
    rate_atl = fields.Float(string='ATL Rate (%)', digits=(16, 2), help="The rate for a payee on the Active Taxpayers List.")
    rate_non_atl = fields.Float(string='Non-ATL Rate (%)', digits=(16, 2),
                                help="The rate for a payee not on the Active Taxpayers List; empty when the same.")
    reference = fields.Char(string='Legal Reference', help="The part of the First Schedule that sets the rate.")
    note = fields.Text(translate=True)
    tax_ids = fields.One2many('account.tax', 'om_pk_wht_section_id', string='Taxes')
    active = fields.Boolean(default=True)

    _code_name_uniq = models.Constraint('unique(code, name)', "A section is listed once.")

    def _compute_display_name(self):
        for section in self:
            section.display_name = '%s %s' % (section.code, section.name)
