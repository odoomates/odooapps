import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

# V, 10 digits, and for an unmatched subcontractor a slash and one or two letters (V1234567890/AB)
VERIFICATION_PATTERN = re.compile(r'V\d{10}(/[A-Z]{1,2})?')
CIS_RATES = {'gross': 0, 'net': 20, 'unmatched': 30}
CIS_STATUSES = [('gross', 'Gross (0%)'), ('net', 'Net (20%)'), ('unmatched', 'Unmatched (30%)')]


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_cis_status = fields.Selection(CIS_STATUSES, string="CIS Status", company_dependent=True, tracking=True,
        help="The CIS status HMRC gave when the subcontractor was verified: the rate deducted from the labour paid. "
             "Empty: the partner is not a CIS subcontractor.")
    om_cis_verification_number = fields.Char(
        string="CIS Verification Number", company_dependent=True,
        help="The number HMRC gave when the subcontractor was verified (V1234567890, followed by /A or /AB for an "
             "unmatched subcontractor).")
    om_cis_verification_date = fields.Date(string="CIS Verified On", company_dependent=True)

    @api.constrains('om_cis_verification_number')
    def _check_om_cis_verification_number(self):
        for partner in self:
            number = partner.om_cis_verification_number
            if number and not VERIFICATION_PATTERN.fullmatch(number.strip().upper()):
                raise ValidationError(self.env._(
                    "The CIS verification number %(number)s is not V followed by 10 digits (and /A or /AB for an "
                    "unmatched subcontractor).", number=number))

    def _om_cis_rate(self):
        """The rate of CIS deducted from the labour paid to the partner, None when it is not a subcontractor."""
        self.ensure_one()
        return CIS_RATES.get(self.commercial_partner_id.om_cis_status)
