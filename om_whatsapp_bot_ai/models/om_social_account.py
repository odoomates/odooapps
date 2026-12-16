from odoo import api, models
from odoo.exceptions import ValidationError


class OmSocialAccount(models.Model):
    _inherit = 'om.social.account'

    @api.constrains('om_ai_active')
    def _check_om_bot_or_assistant(self):
        for account in self.filtered('om_ai_active'):
            if bots := account.sudo().om_bot_ids.filtered('enabled'):
                raise ValidationError(self.env._(
                    "The bot %(bot)s answers on %(account)s: stop it before the AI assistant answers there.",
                    bot=', '.join(bots.mapped('name')), account=account.name))

    def _om_bot_bots(self):
        """ The assistant, where it is on, answers alone. """
        bots = super()._om_bot_bots()
        return bots.browse() if self.om_ai_active else bots
