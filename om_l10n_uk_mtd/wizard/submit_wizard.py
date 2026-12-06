from odoo import fields, models
from odoo.exceptions import UserError

from ..models.vat_return import DECLARATION


class OmL10nUkMtdSubmitWizard(models.TransientModel):
    """The legal declaration before a VAT return goes to HMRC."""
    _name = 'om.l10n.uk.mtd.submit.wizard'
    _description = 'Submit a VAT Return to HMRC'

    return_id = fields.Many2one('om.l10n.uk.vat.return', required=True, readonly=True)
    company_id = fields.Many2one(related='return_id.company_id')
    currency_id = fields.Many2one(related='return_id.currency_id')
    period_key = fields.Char(related='return_id.period_key', readonly=False)
    net_vat = fields.Monetary(related='return_id.net_vat')
    repayment = fields.Boolean(related='return_id.repayment')
    declaration = fields.Text(default=lambda self: str(DECLARATION), readonly=True)
    accepted = fields.Boolean(string='I accept this declaration')

    def action_submit(self):
        self.ensure_one()
        if not self.accepted:
            raise UserError(self.env._("Accept the declaration to submit the return."))
        vat_return = self.return_id
        vat_return.write({'mtd_declaration_user_id': self.env.user.id, 'mtd_declaration_date': fields.Datetime.now()})
        vat_return._mtd_check_ready()
        connection = self.env['om.l10n.uk.mtd.connection']._mtd_for_company(vat_return.company_id)
        return connection._mtd_browser_action('submit', vat_return.id)
