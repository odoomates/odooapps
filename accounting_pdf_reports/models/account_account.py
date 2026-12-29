from odoo import api, fields, models

CASH_FLOW_ACTIVITIES = [
    ('operating', 'Operating Activities'),
    ('investing', 'Investing Activities'),
    ('financing', 'Financing Activities'),
]


class AccountAccount(models.Model):
    _inherit = 'account.account'

    cash_flow_activity = fields.Selection(
        CASH_FLOW_ACTIVITIES, string='Cash Flow Activity',
        help="Section of the Cash Flow Statement for the cash paid or received against this account. "
             "Leave empty to use the section of its type: fixed and non-current assets are investing, "
             "non-current liabilities and equity are financing, the others are operating.",
    )

    @api.model
    def _get_report_accounts(self, domain=()):
        """ :return: the accounts of a report: an account archived later keeps its entries in the reports, without them
        the totals would change; one that never had any is left out """
        groups = self.env['account.move.line']._read_group([('account_id.active', '=', False)], ['account_id'])
        archived = [account.id for [account] in groups]
        return self.search([*domain, '|', ('active', '=', True), ('id', 'in', archived)])
