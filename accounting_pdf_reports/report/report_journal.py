import time
from odoo import api, models, _
from odoo.exceptions import UserError
from odoo.tools import SQL


class ReportJournal(models.AbstractModel):
    _name = 'report.accounting_pdf_reports.report_journal'
    _description = 'Journal Audit Report'

    def lines(self, target_move, journal_ids, sort_selection, data):
        if isinstance(journal_ids, int):
            journal_ids = [journal_ids]

        move_state = ['draft', 'posted']
        if target_move == 'posted':
            move_state = ['posted']

        tables, where_clause = self._get_query_get_sql(data)
        if sort_selection == 'date':
            order = SQL('"account_move_line".date')
        else:
            order = SQL('am.name')
        query = SQL('SELECT "account_move_line".id FROM %s'
                    ', account_move am, account_account acc WHERE "account_move_line".account_id = acc.id '
                    'AND "account_move_line".move_id=am.id AND am.state IN %s '
                    'AND "account_move_line".journal_id IN %s AND %s ORDER BY %s, "account_move_line".move_id',
                    tables, tuple(move_state), tuple(journal_ids), where_clause, order)
        self.env.cr.execute(query)
        ids = (x[0] for x in self.env.cr.fetchall())
        return self.env['account.move.line'].browse(ids)

    def _sum_debit(self, data, journal_id):
        move_state = ['draft', 'posted']
        if data['form'].get('target_move', 'all') == 'posted':
            move_state = ['posted']

        tables, where_clause = self._get_query_get_sql(data)
        self.env.cr.execute(SQL('SELECT SUM(debit) FROM %s, account_move am '
                                'WHERE "account_move_line".move_id=am.id AND am.state IN %s '
                                'AND "account_move_line".journal_id IN %s AND %s ',
                                tables, tuple(move_state), tuple(journal_id.ids), where_clause))
        return self.env.cr.fetchone()[0] or 0.0

    def _sum_credit(self, data, journal_id):
        move_state = ['draft', 'posted']
        if data['form'].get('target_move', 'all') == 'posted':
            move_state = ['posted']

        tables, where_clause = self._get_query_get_sql(data)
        self.env.cr.execute(SQL('SELECT SUM(credit) FROM %s, account_move am '
                                'WHERE "account_move_line".move_id=am.id AND am.state IN %s '
                                'AND "account_move_line".journal_id IN %s AND %s ',
                                tables, tuple(move_state), tuple(journal_id.ids), where_clause))
        return self.env.cr.fetchone()[0] or 0.0

    def _get_taxes(self, data, journal_id):
        move_state = ['draft', 'posted']
        if data['form'].get('target_move', 'all') == 'posted':
            move_state = ['posted']

        tables, where_clause = self._get_query_get_sql(data)
        query = SQL("""
            SELECT rel.account_tax_id, SUM("account_move_line".balance) AS base_amount
            FROM account_move_line_account_tax_rel rel, %s 
            LEFT JOIN account_move am ON "account_move_line".move_id = am.id
            WHERE "account_move_line".id = rel.account_move_line_id
                AND am.state IN %s
                AND "account_move_line".journal_id IN %s
                AND %s
           GROUP BY rel.account_tax_id""", tables, tuple(move_state), tuple(journal_id.ids), where_clause)
        self.env.cr.execute(query)
        ids = []
        base_amounts = {}
        for row in self.env.cr.fetchall():
            ids.append(row[0])
            base_amounts[row[0]] = row[1]


        res = {}
        for tax in self.env['account.tax'].browse(ids):
            self.env.cr.execute(SQL('SELECT sum(debit - credit) FROM %s, account_move am '
                'WHERE "account_move_line".move_id=am.id AND am.state IN %s '
                'AND "account_move_line".journal_id IN %s AND %s AND tax_line_id = %s',
                tables, tuple(move_state), tuple(journal_id.ids), where_clause, tax.id))
            res[tax] = {
                'base_amount': base_amounts[tax.id],
                'tax_amount': self.env.cr.fetchone()[0] or 0.0,
            }
            if journal_id.type == 'sale':
                #sales operation are credits
                res[tax]['base_amount'] = res[tax]['base_amount'] * -1
                res[tax]['tax_amount'] = res[tax]['tax_amount'] * -1
        return res

    def _get_query_get_clause(self, data):
        return self.env['account.move.line'].with_context(data['form'].get('used_context', {}))._query_get()

    def _get_query_get_sql(self, data):
        """ :return: the tables and the conditions of the journal items of the report, as SQL """
        tables, where_clause, where_params = self._get_query_get_clause(data)
        return SQL(tables), SQL(where_clause, *where_params)

    @api.model
    def _get_report_values(self, docids, data=None):
        if not data.get('form'):
            raise UserError(_("Form content is missing, this report cannot be printed."))

        target_move = data['form'].get('target_move', 'all')
        sort_selection = data['form'].get('sort_selection', 'date')
        # the lines are read with SQL: write the pending changes first
        self.env['account.move.line'].flush_model()
        self.env['account.move'].flush_model()

        res = {}
        for journal in data['form']['journal_ids']:
            res[journal] = self.with_context(data['form'].get('used_context', {})).lines(
                target_move, journal, sort_selection, data)
        return {
            'doc_ids': data['form']['journal_ids'],
            'doc_model': self.env['account.journal'],
            'data': data,
            'docs': self.env['account.journal'].browse(data['form']['journal_ids']),
            'time': time,
            'lines': res,
            'sum_credit': self._sum_credit,
            'sum_debit': self._sum_debit,
            'get_taxes': self._get_taxes,
        }
