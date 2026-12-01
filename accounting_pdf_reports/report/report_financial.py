import time
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import SQL


class ReportFinancial(models.AbstractModel):
    _name = 'report.accounting_pdf_reports.report_financial'
    _inherit = 'om.report.currency'
    _description = 'Financial Reports'

    def _compute_account_balance(self, accounts):
        """ compute the balance, debit and credit for the provided accounts
        """
        mapping = {
            'balance': SQL("COALESCE(SUM(debit),0) - COALESCE(SUM(credit), 0) as balance"),
            'debit': SQL("COALESCE(SUM(debit), 0) as debit"),
            'credit': SQL("COALESCE(SUM(credit), 0) as credit"),
        }

        res = {}
        for account in accounts:
            res[account.id] = dict.fromkeys(mapping, 0.0)
        if accounts:
            # the query below reads the journal items from the database
            self.env['account.move.line'].flush_model()
            tables, where_clause, where_params = self.env['account.move.line']._query_get()
            tables = tables.replace('"', '') if tables else "account_move_line"
            wheres = [""]
            if where_clause.strip():
                wheres.append(where_clause.strip())
            filters = " AND ".join(wheres)
            request = SQL(
                "SELECT account_id as id, %s FROM %s WHERE account_id IN %s %s GROUP BY account_id",
                SQL(', ').join(mapping.values()), SQL(tables), tuple(accounts._ids), SQL(filters, *where_params))
            self.env.cr.execute(request)
            for row in self.env.cr.dictfetchall():
                res[row['id']] = row
            if self._fx_converts():
                res.update(self._compute_converted_balance(accounts))
        return res

    def _get_earnings_accounts(self):
        """ The accounts of the earnings not allocated yet: the income, the expense and the unaffected earnings
        account. The unaffected earnings account carries its balance forward (include_initial_balance),
        so it is named with the income and the expense. """
        return self.env['account.account'].with_context(active_test=False).search([
            '|', ('internal_group', 'in', ('income', 'expense')), ('account_type', '=', 'equity_unaffected'),
        ])

    def _compute_converted_balance(self, accounts):
        """ The balance, debit and credit of the accounts, in the currency of the report, when some companies of
        the report keep their books in another one: the movements of a period at the average rates of their
        months, the balances at a date at its rate, the earnings in them at the rates they were earned at """
        context = self.env.context
        domain = self.env['account.move.line']._query_get_domain() + [('account_id', 'in', accounts.ids)]
        period = bool(context.get('date_from') and context.get('strict_range') and not context.get('initial_bal'))
        return self._fx_account_sums(domain, period)

    def _compute_translation_adjustment(self, root):
        """ The currency translation adjustment of a balance sheet that converts the amounts of some of its
        companies: converted at different rates, the balances no longer add up to zero; what is left goes in the
        equity.

        :return: (the section it goes in, its amount), or (False, 0.0) """
        if self.env.context.get('date_from') or not self._fx_converts():
            return False, 0.0
        anchor = self._fx_translation_anchor(root)
        if anchor == root:
            return False, 0.0
        sums = self._fx_account_sums(self.env['account.move.line']._query_get_domain())
        amount = -sum(values['balance'] for values in sums.values())
        if self._fx_currency().is_zero(amount):
            return False, 0.0
        return anchor, amount

    def _compute_earnings_balance(self, report):
        """ The earnings not allocated yet at the date of the report, of the fiscal years before its own or of
        its own up to the date.

        The income and the expense start again at zero every fiscal year. The closing of a year
        allocates its result to the reserves with an entry on the unaffected earnings account, a debit for a
        profit. Their balance is what is not allocated yet. """
        context = self.env.context
        date_to = fields.Date.to_date(context.get('date_to')) or fields.Date.context_today(self)
        company = self.env['res.company'].browse(context.get('company_id')) or self.env.company
        start = company.compute_fiscalyear_dates(date_to)['date_from']
        if report.earnings_period == 'previous':
            scope = {'date_from': False, 'date_to': start - timedelta(days=1), 'strict_range': False}
        else:
            scope = {'date_from': start, 'date_to': date_to, 'strict_range': True}
        balances = self.with_context(**scope, initial_bal=False)._compute_account_balance(
            self._get_earnings_accounts())
        # rounded: a sum of amounts in floating point can leave a residue, printed -0.00
        return {field: company.currency_id.round(sum(value[field] for value in balances.values()))
                for field in ('credit', 'debit', 'balance')}

    def _compute_report_balance(self, reports):
        '''returns a dictionary with key=the ID of a record and value=the credit, debit and balance amount
           computed for this record. If the record is of type :
               'accounts' : it's the sum of the linked accounts
               'account_type' : it's the sum of leaf accoutns with such an account_type
               'account_report' : it's the amount of the related report
               'earnings' : it's the earnings not allocated yet, of the previous fiscal years or of the
                            current one (see _compute_earnings_balance)
               'sum' : it's the sum of the children of this record (aka a 'view' record)'''
        res = {}
        fields = ['credit', 'debit', 'balance']
        for report in reports:
            if report.id in res:
                continue
            res[report.id] = dict((fn, 0.0) for fn in fields)
            if report.type == 'accounts':
                # it's the sum of the linked accounts
                res[report.id]['account'] = self._compute_account_balance(report.account_ids)
                for value in res[report.id]['account'].values():
                    for field in fields:
                        res[report.id][field] += value.get(field)
            elif report.type == 'account_type':
                # it's the sum the leaf accounts with such an account type
                accounts = self.env['account.account'].search(
                    [('account_type', 'in', report.account_type_ids.mapped('type'))])

                res[report.id]['account'] = self._compute_account_balance(accounts)
                for value in res[report.id]['account'].values():
                    for field in fields:
                        res[report.id][field] += value.get(field)
            elif report.type == 'account_report' and report.account_report_id:
                # it's the amount of the linked report
                res2 = self._compute_report_balance(report.account_report_id)
                for key, value in res2.items():
                    for field in fields:
                        res[report.id][field] += value[field]
            elif report.type == 'earnings':
                res[report.id].update(self._compute_earnings_balance(report))
            elif report.type == 'sum':
                # it's the sum of the children of this account.report
                res2 = self._compute_report_balance(report.children_ids)
                for key, value in res2.items():
                    for field in fields:
                        res[report.id][field] += value[field]
        return res

    @api.model
    def _get_as_of_context(self, context):
        """ The context of a balance sheet: the balances at the end date, whatever the start date. """
        return dict(context or {}, date_from=False, strict_range=False, fx_period_start=False)

    def get_account_lines(self, data):
        lines = []
        account_report = self.env['account.financial.report'].search(
            [('id', '=', data['account_report_id'][0])])
        child_reports = account_report._get_children_by_order()
        res = self.with_context(data.get('used_context'))._compute_report_balance(child_reports)
        anchor, translation = self.with_context(data.get('used_context'))._compute_translation_adjustment(
            account_report)
        translation_cmp = 0.0
        if data['enable_filter']:
            comparison_res = self.with_context(
                data.get('comparison_context'))._compute_report_balance(
                child_reports)
            anchor_cmp, translation_cmp = self.with_context(
                data.get('comparison_context'))._compute_translation_adjustment(account_report)
            anchor = anchor or anchor_cmp
            for report_id, value in comparison_res.items():
                res[report_id]['comp_bal'] = value['balance']
                report_acc = res[report_id].get('account')
                if report_acc:
                    for account_id, val in comparison_res[report_id].get('account').items():
                        report_acc[account_id]['comp_bal'] = val['balance']
        translated = anchor._get_children_by_order() if anchor else self.env['account.financial.report']
        chain = anchor
        while chain:
            # the section of the adjustment and the ones above it include it
            if chain.id in res:
                res[chain.id]['balance'] += translation
                if data['enable_filter']:
                    res[chain.id]['comp_bal'] += translation_cmp
            chain = chain.parent_id
        translation_index = False
        for report in child_reports:
            vals = {
                'name': report.name,
                'balance': res[report.id]['balance'] * float(report.sign),
                'type': 'report',
                # style_overwrite defaults to the *string* '0' (automatic formatting),
                # which is truthy: int() it so that we really fall back on report.level
                'level': int(report.style_overwrite or 0) or report.level,
                'account_type': report.type or False, #used to underline the financial report balances
            }
            if data['debit_credit']:
                vals['debit'] = res[report.id]['debit']
                vals['credit'] = res[report.id]['credit']

            if data['enable_filter']:
                vals['balance_cmp'] = res[report.id]['comp_bal'] * float(report.sign)

            lines.append(vals)
            if report in translated:
                translation_index = len(lines)
            if report.display_detail == 'no_detail':
                #the rest of the loop is used to display the details of the financial report, so it's not needed here.
                continue
            if res[report.id].get('account'):
                sub_lines = []
                for account_id, value in res[report.id]['account'].items():
                    #if there are accounts to display, we add them to the lines with a level equals to their level in
                    #the COA + 1 (to avoid having them with a too low level that would conflicts with the level of data
                    #financial reports for Assets, liabilities...)
                    flag = False
                    account = self.env['account.account'].browse(account_id)
                    vals = {
                        'name': self._get_account_name(account),
                        'balance': value['balance'] * float(report.sign) or 0.0,
                        'type': 'account',
                        # must never be False: the template skips rows whose level is 0/False
                        'level': 4 if report.display_detail == 'detail_with_hierarchy' else report.level + 1,
                        'account_type': account.account_type,
                    }
                    if data['debit_credit']:
                        vals['debit'] = value['debit']
                        vals['credit'] = value['credit']
                        if not self.env.company.currency_id.is_zero(vals['debit']) or not self.env.company.currency_id.is_zero(vals['credit']):
                            flag = True
                    if not self.env.company.currency_id.is_zero(vals['balance']):
                        flag = True
                    if data['enable_filter']:
                        vals['balance_cmp'] = value['comp_bal'] * float(report.sign)
                        if not self.env.company.currency_id.is_zero(vals['balance_cmp']):
                            flag = True
                    if flag:
                        sub_lines.append(vals)
                lines += sorted(sub_lines, key=lambda sub_line: sub_line['name'])
                if report in translated:
                    translation_index = len(lines)
        if anchor:
            # the last line of the section of the adjustment, under the lines of the section
            vals = {
                'name': _('Currency translation adjustment'),
                'balance': translation * float(anchor.sign),
                'type': 'report',
                'level': (int(anchor.style_overwrite or 0) or anchor.level) + 1,
                'account_type': False,
            }
            if data['debit_credit']:
                vals.update(debit=0.0, credit=0.0)
            if data['enable_filter']:
                vals['balance_cmp'] = translation_cmp * float(anchor.sign)
            lines.insert(translation_index or len(lines), vals)
        return lines

    def _get_account_name(self, account):
        """ The code and name of an account; with several companies, the accounts of the others say whose they
        are """
        if self._fx_several_companies():
            return self._fx_account_name(account)
        return ' '.join(part for part in (account.code, account.name) if part)

    @api.model
    def _get_report_values(self, docids, data=None):
        if not data.get('form') or not self.env.context.get('active_model') or not self.env.context.get('active_id'):
            raise UserError(_("Form content is missing, this report cannot be printed."))

        model = self.env.context.get('active_model')
        docs = self.env[model].browse(self.env.context.get('active_id'))
        report_lines = self.get_account_lines(data.get('form'))
        used_context = data['form'].get('used_context') or {}
        return {
            'company_summary': self.with_context(used_context)._fx_summary(flows=True),
            'doc_ids': self.ids,
            'doc_model': model,
            'data': data['form'],
            'docs': docs,
            'time': time,
            'get_account_lines': report_lines,
        }
