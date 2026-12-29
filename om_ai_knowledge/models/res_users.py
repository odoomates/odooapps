from odoo import api, fields, models
from odoo.exceptions import AccessError


class ResUsers(models.Model):
    _inherit = 'res.users'

    om_ai_private_articles = fields.Boolean(
        string='AI May Use My Private Articles', copy=False, user_writeable=True,
        help='The AI answers you from your own private Knowledge articles too. They are read when you ask, by the AI '
             'provider of your company. Nobody else gets answers from them.')

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('om_ai_private_articles') for vals in vals_list):
            self._om_ai_check_own_choice()
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('om_ai_private_articles') and self != self.env.user:
            self._om_ai_check_own_choice()
        return super().write(vals)

    @api.model
    def _om_ai_check_own_choice(self):
        if not self.env.su:
            raise AccessError(self.env._(
                'Only the user can let the AI use their private articles, in their preferences.'))
