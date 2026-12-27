from odoo import api, models, _
from odoo.exceptions import UserError


class ReportTax(models.AbstractModel):
    _name = 'report.accounting_pdf_reports.report_tax'
    _inherit = 'om.report.currency'
    _description = 'Tax Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        if not data.get('form'):
            raise UserError(_("Form content is missing, this report cannot be printed."))
        # the entries are read with SQL: write the pending changes first
        self.env.flush_all()
        used_context = data['form'].get('used_context') or {}
        return {
            'data': data['form'],
            'lines': self.get_lines(data.get('form')),
            'company_summary': self.with_context(used_context)._fx_summary(flows=True),
        }

    def _sql_from_amls_one(self):
        sql = ("""SELECT "account_move_line".tax_line_id, """
               """COALESCE(SUM("account_move_line".debit-"account_move_line".credit), 0),
                    "account_move_line".company_id, DATE_TRUNC('month', "account_move_line".date)::date
                    FROM %s
                    WHERE %s GROUP BY "account_move_line".tax_line_id, "account_move_line".company_id,
                                      DATE_TRUNC('month', "account_move_line".date)""")
        return sql

    def _sql_from_amls_two(self):
        # the base of a withholding tax (l10n_account_withholding_tax) is the one of the payment that withholds
        # it: the invoice or the bill only carries the tax that will be withheld
        withholding = ''
        if 'is_withholding_tax_on_payment' in self.env['account.tax']._fields:
            withholding = """AND NOT (COALESCE(t.is_withholding_tax_on_payment, FALSE) AND EXISTS (
                                 SELECT 1 FROM account_move move
                                  WHERE move.id = "account_move_line".move_id AND move.move_type != 'entry'))"""
        sql = """SELECT r.account_tax_id, COALESCE(SUM("account_move_line".debit-"account_move_line".credit), 0),
                        "account_move_line".company_id, DATE_TRUNC('month', "account_move_line".date)::date
                 FROM %s
                 INNER JOIN account_move_line_account_tax_rel r ON ("account_move_line".id = r.account_move_line_id)
                 INNER JOIN account_tax t ON (r.account_tax_id = t.id)
                 WHERE %s """ + withholding + """ GROUP BY r.account_tax_id, "account_move_line".company_id,
                                                    DATE_TRUNC('month', "account_move_line".date)"""
        return sql

    def _tax_sign(self, tax):
        # the balances are debit - credit: sales are credits, printed as positive figures like the purchases
        return -1 if tax['type'] == 'sale' else 1

    def _amount_sign(self, tax):
        # a withholding tax is the opposite of its base: the amount withheld is printed as a positive figure
        return -self._tax_sign(tax) if tax.get('withholding') else self._tax_sign(tax)

    def _compute_from_amls(self, options, taxes):
        #compute the tax amount
        sql = self._sql_from_amls_one()
        # only the tax that is due on the period: the one of a cash basis tax counts on its payment
        tables, where_clause, where_params = self.env['account.move.line'].with_context(tax_exigible=True)._query_get()
        query = sql % (tables, where_clause)
        self.env.cr.execute(query, where_params)
        results = self._convert_rows(self.env.cr.fetchall())
        for result in results:
            if result[0] in taxes:
                # no abs(): a net-negative period (refunds > invoices) must stay negative
                taxes[result[0]]['tax'] += self._amount_sign(taxes[result[0]]) * (result[1] or 0.0)

        #compute the net amount
        sql2 = self._sql_from_amls_two()
        query = sql2 % (tables, where_clause)
        self.env.cr.execute(query, where_params)
        results = self._convert_rows(self.env.cr.fetchall())
        members = self._get_tax_members([result[0] for result in results], taxes)
        for tax_id, amount in results:
            # the base of a group of taxes is the one of each of its taxes
            for member in members.get(tax_id, ()):
                # the withholding module of 18 books the base of a withholding on the side of the tax withheld
                taxes[member]['net'] += self._amount_sign(taxes[member]) * (amount or 0.0)

    def _convert_rows(self, rows):
        """ [(tax id, amount)] of the rows (tax id, amount, company id, month) of the query, the amounts in the
        currency of the report: those of a company in another currency at the average rate of their month. """
        companies = self.env['res.company'].browse({row[2] for row in rows})
        return [(tax_id, self._fx_convert_flow(amount or 0.0, companies.browse(company_id), month))
                for tax_id, amount, company_id, month in rows]

    def _get_tax_members(self, tax_ids, taxes):
        """ {tax id of a base: ids of the taxes of the report it is the base of}: a tax of the report is its own
        member, a group of taxes has the taxes it groups, the report listing those instead of the group. """
        members = {tax_id: [tax_id] for tax_id in tax_ids if tax_id in taxes}
        groups = self.env['account.tax'].with_context(active_test=False).browse(
            [tax_id for tax_id in tax_ids if tax_id not in taxes])
        for group in groups.exists():
            members[group.id] = [child.id for child in group.children_tax_ids if child.id in taxes]
        return members

    def _tax_name(self, tax, several):
        return '%s (%s)' % (tax.name, tax.company_id.name) if several else tax.name

    @api.model
    def get_lines(self, options):
        taxes = {}
        is_withholding = 'is_withholding_tax_on_payment' in self.env['account.tax']._fields
        report_context = dict(options.get('used_context') or {})
        # with several companies, the taxes of the same name say whose they are
        several = self.with_context(report_context)._fx_several_companies()
        # an archived tax still counts for the entries it is on; an active one decides what its members are
        for tax in self.env['account.tax'].with_context(active_test=False).search(
                [('type_tax_use', '!=', 'none')], order='active desc, sequence, id'):
            withholding = is_withholding and tax.is_withholding_tax_on_payment
            if tax.children_tax_ids:
                for child in tax.children_tax_ids:
                    if child.type_tax_use != 'none' or (child.id in taxes and not tax.active):
                        continue
                    taxes[child.id] = {'tax': 0, 'net': 0, 'name': self._tax_name(child, several),
                                       'type': tax.type_tax_use, 'withholding': withholding}
            else:
                taxes[tax.id] = {'tax': 0, 'net': 0, 'name': self._tax_name(tax, several), 'type': tax.type_tax_use,
                                 'withholding': withholding}
        # used_context carries company_id (or the company_ids of all the selected companies) and journal_ids as
        # well; building a fresh context here would make the report span every company of the switcher.
        report_context.update(
            date_from=options['date_from'],
            date_to=options['date_to'],
            state=options['target_move'],
            strict_range=True,
        )
        self.with_context(**report_context)._compute_from_amls(options, taxes)
        groups = dict((tp, []) for tp in ['sale', 'purchase', 'withholding'])
        for tax in taxes.values():
            # keep 0%-rated taxes: they have no tax amount but a real base amount
            if tax['tax'] or tax['net']:
                groups['withholding' if tax['withholding'] else tax['type']].append(tax)
        return groups
