from odoo import models


class OmWhatsappBot(models.Model):
    _inherit = 'om.whatsapp.bot'

    def _account_problems(self):
        return super()._account_problems() + [self.env._(
            "The AI assistant answers on %(account)s: switch it off there, a customer gets one answer only.",
            account=account.name) for account in self.account_ids if account.om_ai_active]
