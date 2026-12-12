from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_cl_ppm_rate = fields.Float(
        string='Chile PPM Rate (%)', digits=(16, 3),
        help="Chile: the rate of the monthly provisional payment (PPM, F29 code 115) applied to the gross income of "
             "the month (code 563), as set by article 84 of the income tax law for the company.")
