from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_in_disputed = fields.Boolean(
        string="Disputed (Schedule III)", copy=False, tracking=True,
        help="The amount due is disputed: shown on the disputed rows of the Schedule III ageing schedule.")
    om_in_credit_quality = fields.Selection(
        [('good', 'Considered good'), ('sicr', 'Significant increase in credit risk'),
         ('impaired', 'Credit impaired')], string="Credit Quality", copy=False, tracking=True,
        help="How the receivable is considered in the Schedule III ageing schedule: Division I shows good and "
             "doubtful (significant increase in credit risk and credit impaired), Division II the three.")
