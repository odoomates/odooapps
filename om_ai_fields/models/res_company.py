from odoo import models


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _om_ai_on_resume(self):
        res = super()._om_ai_on_resume()
        self.env.ref('om_ai_fields.ir_cron_om_ai_field_jobs').sudo()._trigger()
        return res
