from odoo import models


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _om_ai_on_resume(self):
        res = super()._om_ai_on_resume()
        # the knowledge written during the pause has no embeddings yet
        self.env.ref('om_ai_livechat.ir_cron_om_ai_livechat_index').sudo()._trigger()
        return res
