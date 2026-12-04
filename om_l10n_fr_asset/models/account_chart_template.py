from odoo import models

from .res_company import FRENCH_CHARTS


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    def _post_load_data(self, template_code, company, template_data):
        res = super()._post_load_data(template_code, company, template_data)
        if template_code in FRENCH_CHARTS:
            (company or self.env.company)._create_derogatory_accounts()
        return res
