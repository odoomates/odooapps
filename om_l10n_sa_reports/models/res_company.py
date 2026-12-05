from odoo import fields, models

AMOUNT_UNIT_SELECTION = [
    ('exact', 'Riyals and halalas'),
    ('riyals', 'Riyals'),
    ('thousands', 'Thousands'),
    ('millions', 'Millions'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_sa_ifrs_standard = fields.Selection(
        [('full', 'IFRS as endorsed in Saudi Arabia'), ('sme', 'IFRS for SMEs as endorsed in Saudi Arabia')],
        string="Financial Reporting Framework", default='full',
        help="The framework named on the statements: full IFRS as endorsed by SOCPA (listed and public interest "
             "entities), or IFRS for SMEs as endorsed by SOCPA. Both share the same layout.")
    om_sa_amount_unit = fields.Selection(
        AMOUNT_UNIT_SELECTION, string="Statement Amounts in", default='exact',
        help="The unit of the amounts of the Saudi statements; each report can change it.")
    om_sa_pl_presentation = fields.Selection(
        [('nature', 'By nature'), ('function', 'By function')], string="Expenses Presented", default='nature',
        help="The analysis of the expenses in the Statement of Profit or Loss; each report can change it.")
    om_sa_labels = fields.Selection(
        [('user', 'Language of the user'), ('bilingual', 'English and Arabic')], string="Statement Labels",
        default='user', help="The labels of the Saudi statements: in the language of the user, or in English and "
                             "Arabic side by side; each report can change it.")
