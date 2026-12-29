from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_mps_period = fields.Selection(
        [('day', 'Day'), ('week', 'Week'), ('month', 'Month')], 'Material Plan Period', default='week', required=True)
    om_mps_period_count = fields.Integer('Material Plan Periods', default=12, required=True)

    _om_mps_period_count_range = models.Constraint(
        'CHECK(om_mps_period_count BETWEEN 1 AND 60)', 'The material plan shows between 1 and 60 periods.')
