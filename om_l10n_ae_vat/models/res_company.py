from odoo import fields, models

MONTHS = [(str(month), name) for month, name in enumerate(
    ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
     'November', 'December'), start=1)]


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_ae_vat_period = fields.Selection(
        [('monthly', 'Monthly'), ('quarterly', 'Quarterly')], string='UAE VAT Tax Period', default='quarterly',
        help="Length of the VAT tax period given by the FTA on the VAT registration certificate.")
    om_ae_vat_first_month = fields.Selection(
        MONTHS, string='First Month of a Tax Period', default='1',
        help="Month in which one of the quarterly tax periods starts (the stagger of the FTA). For example "
             "February when the periods are February-April, May-July, August-October and November-January.")
