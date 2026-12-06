from odoo import fields, models

MONTHS = [(str(month), name) for month, name in enumerate(
    ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
     'November', 'December'), start=1)]


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_tax_return_period = fields.Selection(
        [('monthly', 'Monthly'), ('quarterly', 'Quarterly'), ('yearly', 'Yearly')], string='Tax Return Period',
        default='quarterly', help="Length of the tax periods of the company, as given by the tax authority.")
    om_tax_return_first_month = fields.Selection(
        MONTHS, string='First Month of a Tax Period', default='1',
        help="A month in which one of the quarterly or yearly tax periods starts. For example February when the "
             "quarters are February-April, May-July, August-October and November-January.")
