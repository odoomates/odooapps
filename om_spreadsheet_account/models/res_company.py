from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    @api.readonly
    @api.model
    def get_fiscal_dates(self, payload):
        """ The fiscal years of the ODOO.FISCALYEAR.START and ODOO.FISCALYEAR.END spreadsheet formulas, from
        compute_fiscalyear_dates, as the reports have them. Core gives the result of each company (False for a
        company that does not exist); only the dates change. """
        results = super().get_fiscal_dates(payload)
        for data, result in zip(payload, results):
            if result:
                company = self.env['res.company'].browse(data['company_id'] or self.env.company.id)
                dates = company.compute_fiscalyear_dates(fields.Date.to_date(data['date']))
                result.update(start=dates['date_from'], end=dates['date_to'])
        return results
