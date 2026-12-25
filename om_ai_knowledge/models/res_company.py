from odoo import models


class ResCompany(models.Model):
    _inherit = 'res.company'

    def write(self, vals):
        res = super().write(vals)
        if 'om_ai_embeddings_model_id' in vals:
            self.env['om.ai.knowledge.passage']._trigger_update()
        return res

    def _om_ai_on_resume(self):
        res = super()._om_ai_on_resume()
        self.env['om.ai.knowledge.passage']._trigger_update()
        return res
