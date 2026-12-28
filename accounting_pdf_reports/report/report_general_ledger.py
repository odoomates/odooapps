import time
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ReportGeneralLedger(models.AbstractModel):
    _name = 'report.accounting_pdf_reports.report_general_ledger'
    _inherit = 'om.report.currency'
    _description = 'General Ledger Report'

    def _get_converted_initial_rows(self, accounts, context):
        """ The rows of the initial balances of the accounts, in the currency of the report, at the closing
        rate, when some companies of the report keep their books in another one """
        domain = self.env['account.move.line'].with_context(context)._query_get_domain() + [
            ('account_id', 'in', accounts.ids)]
        rows = []
        for (account_id,), sums in self.with_context(context)._fx_grouped_sums(domain, ['account_id']).items():
            rows.append({
                'lid': 0, 'account_id': account_id, 'ldate': '', 'lcode': '', 'amount_currency': 0.0,
                'analytic_account_id': '', 'lref': '', 'lname': 'Initial Balance',
                'debit': sums['debit'], 'credit': sums['credit'], 'balance': sums['debit'] - sums['credit'],
                'lpartner_id': '', 'move_name': '', 'move_id': '', 'currency_code': '', 'currency_id': None,
                'invoice_id': '', 'invoice_type': '', 'invoice_number': '', 'partner_name': '',
            })
        return rows

    def _get_account_move_entry(self, accounts, analytic_account_ids,
                                partner_ids, init_balance,
                                sortby, display_account):
        """
        :param:
                accounts: the recordset of accounts
                analytic_account_ids: the recordset of analytic accounts
                init_balance: boolean value of initial_balance
                sortby: sorting by date or partner and journal
                display_account: type of account(receivable, payable and both)

        Returns a dictionary of accounts with following key and value {
                'code': account code,
                'name': account name,
                'debit': sum of total debit amount,
                'credit': sum of total credit amount,
                'balance': total balance,
                'amount_currency': sum of amount_currency,
                'move_lines': list of move line
        }
        """
        cr = self.env.cr
        MoveLine = self.env['account.move.line']
        move_lines = {x: [] for x in accounts.ids}
        # some companies of the report keep their books in another currency: their amounts are converted
        converts = self._fx_converts()

        def fetch_initial(init_accounts, **dates):
            """ :return: the row of the debit, credit and balance of each of the accounts, for these dates """
            if not init_accounts:
                return []
            context = dict(self.env.context, strict_range=True, **dates)
            if analytic_account_ids:
                context['analytic_account_ids'] = analytic_account_ids
            if partner_ids:
                context['partner_ids'] = partner_ids
            if converts or analytic_account_ids:
                return self._get_converted_initial_rows(init_accounts, context)
            init_tables, init_where_clause, init_where_params = MoveLine.with_context(context)._query_get()
            filters = " AND " + init_where_clause if init_where_clause.strip() else ""
            sql = ("""SELECT 0 AS lid, "account_move_line".account_id AS account_id, '' AS ldate,
                '' AS lcode, 0.0 AS amount_currency, 
                '' AS analytic_account_id, '' AS lref, 
                'Initial Balance' AS lname, COALESCE(SUM("account_move_line".debit),0.0) AS debit, 
                COALESCE(SUM("account_move_line".credit),0.0) AS credit, 
                COALESCE(SUM("account_move_line".debit),0) - COALESCE(SUM("account_move_line".credit), 0) as balance, 
                '' AS lpartner_id,\
                '' AS move_name, '' AS move_id, '' AS currency_code,\
                NULL AS currency_id,\
                '' AS invoice_id, '' AS invoice_type, '' AS invoice_number,\
                '' AS partner_name\
                FROM """ + init_tables + """\
                LEFT JOIN account_move m ON ("account_move_line".move_id=m.id)\
                LEFT JOIN res_currency c ON ("account_move_line".currency_id=c.id)\
                LEFT JOIN res_partner p ON ("account_move_line".partner_id=p.id)\
                JOIN account_journal j ON ("account_move_line".journal_id=j.id)\
                WHERE "account_move_line".account_id IN %s""" + filters + ' GROUP BY "account_move_line".account_id')
            params = (tuple(init_accounts.ids),) + tuple(init_where_params)
            cr.execute(sql, params)
            return cr.dictfetchall()

        # the balance sheet accounts carry their whole history, the income and expense accounts start again at zero
        # every fiscal year: what they earned in the years before has a line of its own
        date_from = fields.Date.to_date(self.env.context.get('date_from'))
        brought_forward = False
        if init_balance and date_from:
            fiscal_year_start = self.env['report.accounting_pdf_reports.report_trialbalance']._get_fiscal_year_start(
                date_from)
            carried = accounts.filtered('include_initial_balance')
            restarted = accounts - carried
            rows = fetch_initial(carried, date_from=date_from, date_to=False, initial_bal=True)
            if fiscal_year_start < date_from:
                rows += fetch_initial(restarted, date_from=fiscal_year_start, date_to=date_from - timedelta(days=1),
                                      initial_bal=False)
            for row in rows:
                move_lines[row.pop('account_id')].append(row)
            brought_forward = fetch_initial(restarted, date_from=fiscal_year_start, date_to=False, initial_bal=True)

        sql_sort = '"account_move_line".date, "account_move_line".move_id, "account_move_line".id'
        if sortby == 'sort_journal_partner':
            sql_sort = 'j.code, p.name, "account_move_line".move_id, "account_move_line".id'

        # Prepare sql query base on selected parameters from wizard
        context = dict(self.env.context)
        if analytic_account_ids:
            context['analytic_account_ids'] = analytic_account_ids
        if partner_ids:
            context['partner_ids'] = partner_ids
        tables, where_clause, where_params = MoveLine.with_context(context)._query_get()
        filters = " AND " + where_clause if where_clause.strip() else ""

        # Get move lines base on sql query and Calculate the total balance of move lines
        sql = ('''SELECT "account_move_line".id AS lid, "account_move_line".account_id AS account_id, 
            "account_move_line".date AS ldate, j.code AS lcode, "account_move_line".currency_id, 
            "account_move_line".amount_currency, '' AS analytic_account_id,
            "account_move_line".ref AS lref, "account_move_line".name AS lname, COALESCE("account_move_line".debit,0) AS debit, 
            COALESCE("account_move_line".credit,0) AS credit, 
            COALESCE(SUM("account_move_line".debit),0) - COALESCE(SUM("account_move_line".credit), 0) AS balance,\
            m.name AS move_name, c.symbol AS currency_code, 
            p.name AS partner_name\
            FROM ''' + tables + '''\
            JOIN account_move m ON ("account_move_line".move_id=m.id)\
            LEFT JOIN res_currency c ON ("account_move_line".currency_id=c.id)\
            LEFT JOIN res_partner p ON ("account_move_line".partner_id=p.id)\
            JOIN account_journal j ON ("account_move_line".journal_id=j.id)\
            JOIN account_account acc ON ("account_move_line".account_id = acc.id) \
            WHERE "account_move_line".account_id IN %s ''' + filters + ''' GROUP BY "account_move_line".id, 
            "account_move_line".account_id, "account_move_line".date, j.code, "account_move_line".currency_id, "account_move_line".amount_currency, 
            "account_move_line".ref, "account_move_line".name, m.name, c.symbol, p.name ORDER BY ''' + sql_sort)
        params = (tuple(accounts.ids),) + tuple(where_params)
        cr.execute(sql, params)

        # the running balance of each account: what its previous lines (and the initial balance) add up to,
        # summed as the lines come, not again from the first line for each one
        previous = {}
        for account_id, lines in move_lines.items():
            balance = 0
            for line in lines:
                balance += line['debit'] - line['credit']
            previous[account_id] = balance
        rows = cr.dictfetchall()
        if analytic_account_ids:
            # the part of each journal item its distribution gives the analytic accounts chosen
            report = self.with_context(analytic_account_ids=analytic_account_ids)
            for row, line in zip(rows, MoveLine.browse([row['lid'] for row in rows]), strict=True):
                row['debit'] = report._fx_item_amount(line, 'debit')
                row['credit'] = report._fx_item_amount(line, 'credit')
                row['balance'] = row['debit'] - row['credit']
                row['amount_currency'] = line.currency_id.round(
                    line.amount_currency * report._fx_analytic_share(line))
        if converts:
            companies = {line.id: line.company_id for line in MoveLine.browse([row['lid'] for row in rows])}
            for row in rows:
                company = companies[row['lid']]
                row['debit'] = self._fx_convert(row['debit'], company)
                row['credit'] = self._fx_convert(row['credit'], company)
                row['balance'] = row['debit'] - row['credit']
        for row in rows:
            account_id = row.pop('account_id')
            row['balance'] += previous[account_id]
            previous[account_id] += row['debit'] - row['credit']
            move_lines[account_id].append(row)

        # Calculate the debit, credit and balance for Accounts
        account_res = []
        several_companies = self._fx_several_companies()
        for account in accounts:
            currency = account.currency_id and account.currency_id or self.env.company.currency_id
            res = dict((fn, 0.0) for fn in ['credit', 'debit', 'balance'])
            res['code'] = account.code
            res['name'] = account.name
            if several_companies:
                # the code of an account of another company is the one it has there
                res['code'] = self._fx_account_code(account)
                owner = self._fx_account_owner(account)
                res['name'] = '%s (%s)' % (account.name, owner) if owner else account.name
            res['move_lines'] = move_lines[account.id]
            for line in res.get('move_lines'):
                res['debit'] += line['debit']
                res['credit'] += line['credit']
                res['balance'] = line['balance']
            if display_account == 'all':
                account_res.append(res)
            if display_account == 'movement' and res.get('move_lines'):
                account_res.append(res)
            if display_account == 'not_zero' and not currency.is_zero(res['balance']):
                account_res.append(res)
        if brought_forward:
            debit = sum(row['debit'] for row in brought_forward)
            credit = sum(row['credit'] for row in brought_forward)
            company_currency = self.env.company.currency_id
            if not company_currency.is_zero(debit) or not company_currency.is_zero(credit):
                account_res.append({
                    'code': '',
                    'name': _('Result Brought Forward'),
                    'debit': debit,
                    'credit': credit,
                    'balance': debit - credit,
                    'move_lines': [],
                })
        return account_res

    @api.model
    def _get_report_values(self, docids, data=None):
        if not data.get('form') or not self.env.context.get('active_model'):
            raise UserError(_("Form content is missing, this report cannot be printed."))
        # the entries are read with SQL: write the pending changes first
        self.env.flush_all()
        model = self.env.context.get('active_model')
        docs = self.env[model].browse(self.env.context.get('active_ids', []))
        init_balance = data['form'].get('initial_balance', True)
        sortby = data['form'].get('sortby', 'sort_date')
        display_account = data['form']['display_account']
        codes = []
        if data['form'].get('journal_ids', False):
            codes = [journal.code for journal in
                     self.env['account.journal'].search(
                         [('id', 'in', data['form']['journal_ids'])])]
        analytic_account_ids = False
        if data['form'].get('analytic_account_ids', False):
            analytic_account_ids = self.env['account.analytic.account'].search(
                [('id', 'in', data['form']['analytic_account_ids'])])
        partner_ids = False
        if data['form'].get('partner_ids', False):
            partner_ids = self.env['res.partner'].search(
                [('id', 'in', data['form']['partner_ids'])])
        if model == 'account.account':
            accounts = docs
        else:
            domain = []
            if data['form'].get('account_ids', False):
                domain.append(('id', 'in', data['form']['account_ids']))
            accounts = self.env['account.account'].search(domain)
        accounts_res = self.with_context(
            data['form'].get('used_context', {}))._get_account_move_entry(
            accounts,
            analytic_account_ids,
            partner_ids,
            init_balance, sortby, display_account)
        return {
            'company_summary': self.with_context(data['form'].get('used_context', {}))._fx_summary(),
            'doc_ids': docids,
            'doc_model': model,
            'data': data['form'],
            'docs': docs,
            'time': time,
            'Accounts': accounts_res,
            'print_journal': codes,
            'accounts': accounts,
            'partner_ids': partner_ids,
            'analytic_account_ids': analytic_account_ids,
        }
