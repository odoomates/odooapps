from odoo import api, models


class OmAiChange(models.Model):
    _inherit = 'om.ai.change'

    @api.model
    def _app_name(self):
        if self.env.context.get('om_ai_assistant'):
            return self.env._('AI Assistant')
        return super()._app_name()
