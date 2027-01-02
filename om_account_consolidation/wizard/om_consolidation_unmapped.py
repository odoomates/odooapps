from odoo import api, fields, models


class OmConsolidationUnmapped(models.TransientModel):
    """An account with a balance that maps to no account of the group chart."""
    _name = 'om.consolidation.unmapped'
    _description = 'Unmapped Account'
    _order = 'company_id, code'

    group_id = fields.Many2one('om.consolidation.group', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    account_id = fields.Many2one('account.account', readonly=True)
    code = fields.Char(readonly=True)
    account_type = fields.Selection(related='account_id.account_type')
    currency_id = fields.Many2one(related='company_id.currency_id')
    balance = fields.Monetary(readonly=True)

    @api.model
    def _om_open(self, group, date_to, date_from=False):
        unmapped = group._om_unmapped(date_to, date_from)
        if not unmapped:
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'type': 'success', 'title': self.env._("Mapping complete"),
                           'message': self.env._("Every account with a balance maps to the group chart.")},
            }
        records = self.create([{
            'group_id': group.id, 'company_id': company.id, 'account_id': account.id,
            'code': account.with_company(company).code, 'balance': balance,
        } for company, account, balance in unmapped])
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Unmapped Accounts"),
            'res_model': self._name,
            'view_mode': 'list',
            'domain': [('id', 'in', records.ids)],
            'context': {'create': False},
            'target': 'new',
        }
