from odoo import fields, models


class AccountTax(models.Model):
    _inherit = 'account.tax'

    om_pk_wht_section_id = fields.Many2one(
        'om.l10n.pk.wht.section', string='Withholding Section', index='btree_not_null',
        help="Pakistan: the section of the Income Tax Ordinance this withholding tax is deducted under.")
    om_pk_wht_kind = fields.Selection(
        [('atl', 'On the ATL'), ('non_atl', 'Not on the ATL')], string='Payee Status',
        help="Pakistan: the rate of the tax is the rate for a payee on the Active Taxpayers List, or for a payee not "
             "on it. When a bill is paid, the tax of the section matching the status of the vendor is withheld.")

    def _om_pk_wht_tax_for(self, partner, date):
        """The tax to withhold instead of this one from a payment to ``partner`` on ``date``: the tax of the same
        section for the ATL status of the partner, or the tax of its exemption certificate (none when exempt)."""
        self.ensure_one()
        section = self.om_pk_wht_section_id
        if not section or not self.is_withholding_tax or not partner:
            return self
        exemption = partner.commercial_partner_id._om_pk_wht_exemption(section, date, self.company_id)
        if exemption:
            return exemption.tax_id
        kind = 'non_atl' if partner.commercial_partner_id.om_pk_atl_status == 'inactive' else 'atl'
        if not self.om_pk_wht_kind or self.om_pk_wht_kind == kind:
            return self
        return self.with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id), ('om_pk_wht_section_id', '=', section.id),
            ('om_pk_wht_kind', '=', kind), ('type_tax_use', '=', self.type_tax_use),
            ('is_withholding_tax', '=', True),
        ], limit=1) or self
