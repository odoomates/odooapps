from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_pk_atl_status = fields.Selection(
        [('active', 'On the ATL'), ('inactive', 'Not on the ATL')], string='ATL Status', tracking=True,
        help="Pakistan: whether the partner is on the Active Taxpayers List (income tax) of the FBR. Income tax is "
             "withheld at the higher non-ATL rate from the payments to a vendor not on the list; not checked counts "
             "as on the list.")
    om_pk_atl_date = fields.Date(string='ATL Checked On', help="The date of the Active Taxpayers List checked.")
    om_pk_wht_exemption_ids = fields.One2many('om.l10n.pk.wht.exemption', 'partner_id',
                                              string='Withholding Exemptions')

    def _om_pk_wht_exemption(self, section, date, company):
        """The exemption certificate of the partner valid for ``section`` on ``date``, if any."""
        self.ensure_one()
        return self.env['om.l10n.pk.wht.exemption'].search([
            ('partner_id', '=', self.id), ('company_id', 'in', (company.id, False)),
            '|', ('section_id', '=', section.id), ('section_id', '=', False),
            '|', ('date_from', '=', False), ('date_from', '<=', date),
            '|', ('date_to', '=', False), ('date_to', '>=', date),
        ], order='section_id, date_from desc', limit=1)

    def _om_pk_ntn(self):
        """The NTN of the partner, the digits only."""
        self.ensure_one()
        return ''.join(char for char in (self.vat or '') if char.isdigit())

    def _om_pk_cnic(self):
        self.ensure_one()
        return ''.join(char for char in (self.additional_identifiers or {}).get('PK_CN', '') if char.isdigit())
