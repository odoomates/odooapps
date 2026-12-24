from odoo import models


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _om_ai_on_resume(self):
        res = super()._om_ai_on_resume()
        self.env['om.ai.conversation.message']._trigger_queue()
        return res
