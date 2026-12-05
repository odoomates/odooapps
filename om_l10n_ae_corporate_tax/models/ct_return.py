from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command, Domain
from odoo.tools import format_amount, format_date
from odoo.tools.binary import BinaryBytes

from . import ct_file, ct_rules


class OmL10nAeCtReturn(models.Model):
    """The UAE corporate tax return of a company for a tax period (its financial year): the accounting schedule
    from the IFRS statements, the adjustments to the taxable income, the elections, the interest limitation, the
    tax losses, the tax and the related parties schedule. Draft, then filed with the FTA reference (locked).

    The figures are a working paper for the return entered on EmaraTax; they are computed again on request and
    the lines changed by hand are kept.
    """
    _name = 'om.l10n.ae.ct.return'
    _description = 'UAE Corporate Tax Return'
    _inherit = ['mail.thread']
    _order = 'date_to desc, id desc'
    _check_company_auto = True

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from, date_to)',
        "There is already a corporate tax return of this company for this tax period.",
    )

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', string="Company", required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True,
        help="The taxable person; its branches are included.")
    currency_id = fields.Many2one(related='company_id.currency_id')
    trn = fields.Char(string="TRN", related='company_id.vat')
    date_from = fields.Date(string="Tax Period", required=True, default=lambda self: self._default_dates()[0],
                            tracking=True)
    date_to = fields.Date(string="To", required=True, default=lambda self: self._default_dates()[1], tracking=True)
    due_date = fields.Date(string="Due Date", compute='_compute_due_date', store=True,
                           help="The return is filed and the tax paid within nine months from the end of the "
                                "tax period.")
    state = fields.Selection([('draft', 'Draft'), ('filed', 'Filed')], string="Status", default='draft',
                             required=True, tracking=True)
    fta_reference = fields.Char(string="FTA Reference", tracking=True, copy=False,
                                help="The reference EmaraTax gives to the filed return.")
    filing_date = fields.Date(string="Filing Date", tracking=True, copy=False)
    compute_date = fields.Datetime(string="Computed On", readonly=True, copy=False)

    # accounting schedule
    framework = fields.Selection(related='company_id.om_ifrs_framework', string="Accounting Standards")
    audited = fields.Boolean(string="Audited Financial Statements")
    auditor = fields.Char(string="Auditor")
    revenue = fields.Monetary(string="Revenue", readonly=True)
    accounting_income = fields.Monetary(string="Accounting Income", readonly=True,
                                        help="The profit or loss for the year of the Statement of Profit or Loss.")
    income_tax_expense = fields.Monetary(string="Income Tax in the Books", readonly=True)
    total_assets = fields.Monetary(string="Total Assets", readonly=True)
    total_liabilities = fields.Monetary(string="Total Liabilities", readonly=True)
    total_equity = fields.Monetary(string="Total Equity", readonly=True)

    # elections
    sbr_elected = fields.Boolean(string="Small Business Relief", tracking=True,
                                 help="Elect to be treated as having no taxable income for the period.")
    sbr_earlier_below = fields.Boolean(
        string="Earlier Periods at or below the Limit",
        help="The revenue of every earlier tax period was at or below the Small Business Relief limit.")
    qfzp = fields.Boolean(string="Qualifying Free Zone Person", tracking=True)
    qfzp_non_qualifying_revenue = fields.Monetary(
        string="Non-Qualifying Revenue",
        help="Revenue that is not qualifying income (de minimis requirement).")
    qfzp_taxed_income = fields.Monetary(
        string="Income Taxed at the Rate",
        help="Taxable income of the period that is not qualifying income and is taxed at the rate (immovable "
             "property with non-free zone persons, a domestic or foreign permanent establishment...).")
    realisation_basis = fields.Boolean(string="Realisation Basis",
                                       help="Unrealised gains and losses are taken only when realised.")
    foreign_pe_exemption = fields.Boolean(string="Foreign Permanent Establishment Exemption")

    # adjustments, interest, losses, tax
    line_ids = fields.One2many('om.l10n.ae.ct.return.line', 'return_id', string="Adjustments")
    net_interest = fields.Monetary(string="Net Interest Expenditure", readonly=True)
    depreciation = fields.Monetary(string="Depreciation and Amortisation", readonly=True)
    tax_ebitda = fields.Monetary(string="Tax EBITDA", readonly=True)
    interest_bf = fields.Monetary(string="Disallowed Interest Brought Forward",
                                  help="Net interest disallowed in earlier periods and not deducted yet.")
    interest_capacity = fields.Monetary(string="Deductible Interest Limit", readonly=True)
    interest_disallowed = fields.Monetary(string="Interest Disallowed", readonly=True)
    interest_used = fields.Monetary(string="Interest Brought Forward Deducted", readonly=True)
    interest_cf = fields.Monetary(string="Disallowed Interest Carried Forward", readonly=True)
    adjustments_total = fields.Monetary(string="Total Adjustments", readonly=True)
    adjusted_income = fields.Monetary(string="Taxable Income before Losses", readonly=True)
    losses_bf = fields.Monetary(string="Tax Losses Brought Forward",
                                help="Taken from the previous return of the company when it is computed, if any.")
    losses_used = fields.Monetary(string="Tax Losses Used", readonly=True)
    losses_cf = fields.Monetary(string="Tax Losses Carried Forward", readonly=True)
    taxable_income = fields.Monetary(string="Taxable Income", readonly=True)
    tax_before_credit = fields.Monetary(string="Corporate Tax", readonly=True)
    foreign_tax_credit = fields.Monetary(string="Foreign Tax Credit",
                                         help="Tax paid abroad on income taxed here; it cannot exceed the tax.")
    credit_used = fields.Monetary(string="Foreign Tax Credit Used", readonly=True)
    tax_payable = fields.Monetary(string="Corporate Tax Payable", readonly=True)
    related_line_ids = fields.One2many('om.l10n.ae.ct.related.line', 'return_id', string="Related Parties")
    checks_html = fields.Html(string="Checks", compute='_compute_checks_html', sanitize=False)
    provision_move_id = fields.Many2one('account.move', string="Provision Entry", readonly=True, copy=False,
                                        check_company=True)
    xlsx_file = fields.Binary(string="Excel File", readonly=True, attachment=True, copy=False)
    xlsx_filename = fields.Char(readonly=True, copy=False)

    # ------------------------------------------------------------------
    # Defaults and computes
    # ------------------------------------------------------------------

    @api.model
    def _default_dates(self):
        """The last financial year that has ended."""
        today = fields.Date.context_today(self)
        current = self.env.company.compute_fiscalyear_dates(today)
        previous = self.env.company.compute_fiscalyear_dates(current['date_from'] - timedelta(days=1))
        return previous['date_from'], previous['date_to']

    @api.depends('date_from', 'date_to')
    def _compute_name(self):
        for record in self:
            if not record.date_to:
                record.name = self.env._("Corporate Tax Return")
            elif record.date_from and record.date_from.year != record.date_to.year:
                record.name = self.env._("Corporate Tax %(start)s-%(end)s", start=record.date_from.year,
                                         end=record.date_to.year)
            else:
                record.name = self.env._("Corporate Tax %(year)s", year=record.date_to.year)

    @api.depends('date_to')
    def _compute_due_date(self):
        for record in self:
            record.due_date = ct_rules.due_date(record.date_to) if record.date_to else False

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for record in self:
            if record.date_from > record.date_to:
                raise UserError(self.env._("The tax period ends before it starts."))

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def _om_companies(self):
        self.ensure_one()
        return self.env['res.company'].browse(self.env['account.move.line']._branch_ids(self.company_id.ids))

    def _om_tag_balance(self, tag):
        """The balance (debit - credit) of the posted journal items of the period on the accounts carrying
        ``tag``, of the company and its branches."""
        groups = self.env['account.move.line']._read_group([
            ('company_id', 'in', self._om_companies().ids), ('parent_state', '=', 'posted'),
            ('date', '>=', self.date_from), ('date', '<=', self.date_to), ('account_id.tag_ids', 'in', tag.ids),
        ], [], ['balance:sum'])
        return groups[0][0] if groups else 0.0

    def _om_elections(self):
        return {'realisation': self.realisation_basis, 'foreign_pe': self.foreign_pe_exemption}

    def _om_category_amounts(self, data):
        """{category: amount} of the adjustments computed from the books: positive adds to the taxable income."""
        amounts = {}
        elections = self._om_elections()
        categories = self.env['om.l10n.ae.ct.category'].search([('source', '!=', 'manual')])
        for category in categories:
            if category.election and not elections.get(category.election):
                continue
            if category.source == 'income_tax':
                base = data['income_tax']
            elif category.tag_id:
                base = self._om_tag_balance(category.tag_id)
            else:
                continue
            amount = self.currency_id.round(base * category.percent / 100.0)
            if not self.currency_id.is_zero(amount):
                amounts[category] = amount
        return amounts

    def _om_previous_return(self):
        return self.search([('company_id', '=', self.company_id.id), ('date_to', '<', self.date_from)],
                           order='date_to desc', limit=1)

    def _om_sbr(self):
        """(applies, reason) of the Small Business Relief for this return."""
        company = self.company_id
        earlier = self.search([('company_id', '=', company.id), ('date_to', '<', self.date_from),
                               ('revenue', '>', company.om_ae_ct_sbr_threshold)], limit=1)
        eligible, reason = ct_rules.small_business_relief(
            self.revenue, self.date_to, company.om_ae_ct_sbr_threshold, company.om_ae_ct_sbr_last_date,
            self.sbr_earlier_below and not earlier)
        if eligible and self.qfzp:
            eligible, reason = False, 'qfzp'
        return self.sbr_elected and eligible, reason

    def _om_qfzp(self):
        """(qualifying, limit) of the free zone status: elected and meeting the de minimis requirement."""
        company = self.company_id
        met, limit = ct_rules.qfzp_de_minimis(self.qfzp_non_qualifying_revenue, self.revenue,
                                              company.om_ae_ct_qfzp_percent, company.om_ae_ct_qfzp_cap)
        return self.qfzp and met, limit

    def action_compute(self):
        Line = self.env['om.l10n.ae.ct.return.line'].with_context(om_ae_ct_compute=True)
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Reset the return to draft to compute it again."))
            company = record.company_id
            data = company._om_ifrs_financial_data(record.date_from, record.date_to)
            previous = record._om_previous_return()
            values = {
                'revenue': data['revenue'],
                'accounting_income': data['net_profit'],
                'income_tax_expense': data['income_tax'],
                'total_assets': data['total_assets'],
                'total_liabilities': data['total_liabilities'],
                'total_equity': data['total_equity'],
            }
            if previous and previous.compute_date:
                values.update(losses_bf=previous.losses_cf, interest_bf=previous.interest_cf)
            record.write(values)

            # adjustments from the books: lines changed by hand keep their amount
            lines = record.line_ids.with_context(om_ae_ct_compute=True)
            existing = {line.category_id: line for line in lines if line.category_id and not line.code}
            amounts = record._om_category_amounts(data)
            for category, amount in amounts.items():
                line = existing.pop(category, None)
                if line:
                    update = {'computed_amount': amount}
                    if not line.is_manual:
                        update['amount'] = amount
                    line.write(update)
                else:
                    Line.create({'return_id': record.id, 'category_id': category.id, 'name': category.name,
                                 'sequence': category.sequence, 'amount': amount, 'computed_amount': amount})
            for line in existing.values():
                if line.is_manual:
                    line.write({'computed_amount': 0.0})
                else:
                    line.unlink()

            # interest limitation: on the income before it (accounting income and the other adjustments)
            net_interest = data['finance_costs'] - data['finance_income']
            depreciation = data['depreciation']
            other = sum(line.amount for line in record.line_ids if line.code != 'interest')
            before_interest = record.accounting_income + other
            ebitda = before_interest + max(net_interest, 0.0) + depreciation
            interest = ct_rules.interest_limitation(net_interest, ebitda, record.interest_bf,
                                                    company.om_ae_ct_interest_threshold,
                                                    company.om_ae_ct_interest_percent)
            interest_line = record.line_ids.with_context(om_ae_ct_compute=True).filtered(
                lambda line: line.code == 'interest')
            adjustment = record.currency_id.round(interest['adjustment'])
            if interest_line and not interest_line.is_manual:
                interest_line.write({'amount': adjustment, 'computed_amount': adjustment})
            elif interest_line:
                interest_line.write({'computed_amount': adjustment})
            elif not record.currency_id.is_zero(adjustment):
                Line.create({'return_id': record.id, 'code': 'interest', 'sequence': 900, 'amount': adjustment,
                             'computed_amount': adjustment,
                             'name': self.env._("General interest deduction limitation")})
            record.write({
                'net_interest': net_interest, 'depreciation': depreciation, 'tax_ebitda': ebitda,
                'interest_capacity': interest['capacity'], 'interest_disallowed': interest['disallowed'],
                'interest_used': interest['used'], 'interest_cf': interest['carried_forward'],
            })
            record._om_compute_tax()
            record._om_compute_related()
            record.write({'compute_date': fields.Datetime.now(), 'xlsx_file': False, 'xlsx_filename': False})
        return True

    def _om_compute_tax(self):
        """The taxable income and the tax from the accounting income, the adjustments, the losses and the
        elections."""
        for record in self:
            company = record.company_id
            currency = record.currency_id
            adjustments = sum(record.line_ids.mapped('amount'))
            adjusted = record.accounting_income + adjustments
            sbr, _reason = record._om_sbr()
            qfzp, _limit = record._om_qfzp()
            if sbr:
                losses = {'used': 0.0, 'taxable_income': 0.0, 'carried_forward': record.losses_bf}
                tax = 0.0
            else:
                losses = ct_rules.tax_losses(adjusted, record.losses_bf, company.om_ae_ct_loss_cap)
                tax = ct_rules.corporate_tax(losses['taxable_income'], company.om_ae_ct_rate, company.om_ae_ct_band,
                                             qfzp=qfzp, qfzp_taxed_income=record.qfzp_taxed_income)
            tax = currency.round(tax)
            payable, credit = ct_rules.tax_payable(tax, record.foreign_tax_credit)
            record.write({
                'adjustments_total': adjustments, 'adjusted_income': adjusted,
                'losses_used': currency.round(losses['used']), 'losses_cf': currency.round(losses['carried_forward']),
                'taxable_income': currency.round(losses['taxable_income']), 'tax_before_credit': tax,
                'credit_used': credit, 'tax_payable': payable,
            })

    def _om_compute_related(self):
        """The transactions of the period with the related parties and connected persons: income and expenses of
        the posted journal items, partner by partner."""
        Related = self.env['om.l10n.ae.ct.related.line']
        for record in self:
            record.related_line_ids.unlink()
            groups = self.env['account.move.line']._read_group([
                ('company_id', 'in', record._om_companies().ids), ('parent_state', '=', 'posted'),
                ('date', '>=', record.date_from), ('date', '<=', record.date_to),
                ('partner_id.commercial_partner_id.om_ae_related_party', '!=', False),
                ('account_id.internal_group', 'in', ('income', 'expense')),
            ], ['partner_id', 'account_id'], ['balance:sum'])
            totals = {}
            for partner, account, balance in groups:
                commercial = partner.commercial_partner_id
                entry = totals.setdefault(commercial, {'income': 0.0, 'expense': 0.0})
                if account.internal_group == 'income':
                    entry['income'] -= balance
                else:
                    entry['expense'] += balance
            Related.create([{
                'return_id': record.id, 'partner_id': partner.id, 'kind': partner.om_ae_related_party,
                'relationship': partner.om_ae_relationship, 'income': values['income'],
                'expense': values['expense'],
            } for partner, values in totals.items()])

    # ------------------------------------------------------------------
    # Checks and flags
    # ------------------------------------------------------------------

    def _om_notes(self):
        """[(level, text)] of what the return should look at: elections that do not apply, disclosure
        thresholds, missing data."""
        self.ensure_one()
        company = self.company_id
        currency = self.currency_id
        notes = []

        def money(amount):
            return format_amount(self.env, amount, currency)

        if not self.compute_date:
            return [('info', self.env._("Compute the return to read the figures from the books."))]
        sbr, reason = self._om_sbr()
        if self.sbr_elected and not sbr:
            reasons = {
                'revenue': self.env._("the revenue of the period is above %(limit)s",
                                      limit=money(company.om_ae_ct_sbr_threshold)),
                'period': self.env._("the tax period ends after %(date)s",
                                     date=format_date(self.env, company.om_ae_ct_sbr_last_date)),
                'earlier': self.env._("the revenue of an earlier period was above the limit (or it is not "
                                      "confirmed)"),
                'qfzp': self.env._("a Qualifying Free Zone Person cannot elect it"),
            }
            notes.append(('danger', self.env._("Small Business Relief does not apply: %(reason)s. The tax is "
                                               "computed without it.", reason=reasons[reason])))
        elif sbr:
            notes.append(('success', self.env._("Small Business Relief: the company is treated as having no "
                                                "taxable income for the period.")))
        if self.qfzp:
            qualifying, limit = self._om_qfzp()
            if not qualifying:
                notes.append(('danger', self.env._(
                    "Free zone de minimis not met: non-qualifying revenue %(revenue)s is above %(limit)s. The "
                    "company is not a Qualifying Free Zone Person for the period: the standard rates apply.",
                    revenue=money(self.qfzp_non_qualifying_revenue), limit=money(limit))))
        if self.interest_disallowed:
            notes.append(('warning', self.env._(
                "Net interest of %(amount)s is above the deductible limit: it is added back and carried forward "
                "(up to 10 years).", amount=money(self.interest_disallowed))))
        related = self.related_line_ids
        income = sum(related.mapped('income'))
        expense = sum(related.mapped('expense'))
        if income + expense > company.om_ae_ct_tp_total:
            notes.append(('warning', self.env._(
                "Transactions with related parties and connected persons (%(amount)s) are above %(limit)s: file "
                "the transfer pricing disclosure form.", amount=money(income + expense),
                limit=money(company.om_ae_ct_tp_total))))
        for label, amount in ((self.env._("income"), income), (self.env._("expenses"), expense)):
            if amount > company.om_ae_ct_tp_category:
                notes.append(('warning', self.env._(
                    "Related party %(category)s of %(amount)s are above %(limit)s: disclose them.",
                    category=label, amount=money(amount), limit=money(company.om_ae_ct_tp_category))))
        for line in related.filtered(lambda line: line.kind == 'connected'
                                     and line.expense > company.om_ae_ct_tp_connected):
            notes.append(('warning', self.env._(
                "Payments to the connected person %(partner)s (%(amount)s) are above %(limit)s.",
                partner=line.partner_id.display_name, amount=money(line.expense),
                limit=money(company.om_ae_ct_tp_connected))))
        if self.revenue >= company.om_ae_ct_master_file_revenue:
            notes.append(('info', self.env._("Revenue of %(limit)s or more: keep a master file and a local file.",
                                             limit=money(company.om_ae_ct_master_file_revenue))))
        if not self.trn:
            notes.append(('warning', self.env._("The company has no TRN.")))
        return notes

    @api.depends('compute_date', 'sbr_elected', 'qfzp', 'related_line_ids', 'interest_disallowed', 'revenue')
    def _compute_checks_html(self):
        for record in self:
            notes = record._om_notes() if record.id else []
            record.checks_html = ''.join(
                '<div class="alert alert-%s mb-2" role="alert">%s</div>' % (
                    level, text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
                for level, text in notes)

    # ------------------------------------------------------------------
    # Provision, files, states
    # ------------------------------------------------------------------

    def action_create_provision(self):
        """A draft entry at the end of the period for the corporate tax not yet in the books: the tax payable
        minus the income tax expense already booked."""
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        if self.provision_move_id and self.provision_move_id.state != 'cancel':
            raise UserError(self.env._("The return has a provision entry already: %s.", self.provision_move_id.name))
        company = self.company_id
        expense = company.om_ae_ct_expense_account_id or self.env['account.chart.template'].with_company(
            company).ref('uae_account_440900', raise_if_not_found=False)
        payable = company.om_ae_ct_payable_account_id
        if not expense or not payable:
            raise UserError(self.env._(
                "Choose the corporate tax expense and payable accounts in Accounting > Settings > UAE Corporate "
                "Tax."))
        journal = company.om_ae_ct_journal_id or self.env['account.journal'].search(
            [('company_id', '=', company.id), ('type', '=', 'general')], limit=1)
        amount = self.currency_id.round(self.tax_payable - self.income_tax_expense)
        if self.currency_id.is_zero(amount):
            raise UserError(self.env._("The corporate tax of the period is in the books already."))
        label = self.env._("Corporate tax provision %s", self.name)
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': journal.id, 'date': self.date_to, 'ref': label,
            'company_id': company.id,
            'line_ids': [
                Command.create({'account_id': expense.id, 'name': label,
                                'debit': max(amount, 0.0), 'credit': max(-amount, 0.0)}),
                Command.create({'account_id': payable.id, 'name': label,
                                'debit': max(-amount, 0.0), 'credit': max(amount, 0.0)}),
            ],
        })
        self.provision_move_id = move
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'view_mode': 'form',
                'res_id': move.id}

    def _om_file_data(self):
        self.ensure_one()
        selection = dict(self.env['om.l10n.ae.ct.related.line']._fields['kind'].selection)
        return {
            'company': self.company_id.name, 'trn': self.trn or '', 'name': self.name,
            'period': '%s - %s' % (format_date(self.env, self.date_from), format_date(self.env, self.date_to)),
            'due_date': format_date(self.env, self.due_date),
            'currency': self.currency_id.name,
            'sections': self._om_sections(),
            'related': [(line.partner_id.display_name, selection.get(line.kind, ''), line.relationship or '',
                         line.income, line.expense) for line in self.related_line_ids],
            'notes': [text for _level, text in self._om_notes()],
        }

    def _om_sections(self):
        """[(title, [(label, value)])] of the working paper, in the order of the return; a value is an amount,
        a text or a boolean."""
        self.ensure_one()
        yes_no = {True: self.env._("Yes"), False: self.env._("No")}
        return [
            (self.env._("Accounting schedule"), [
                (self.env._("Accounting standards"), dict(self.company_id._fields['om_ifrs_framework'].selection).get(
                    self.framework, '')),
                (self.env._("Audited financial statements"), yes_no[self.audited]),
                (self.env._("Auditor"), self.auditor or ''),
                (self.env._("Revenue"), self.revenue),
                (self.env._("Accounting income"), self.accounting_income),
                (self.env._("Total assets"), self.total_assets),
                (self.env._("Total liabilities"), self.total_liabilities),
                (self.env._("Total equity"), self.total_equity),
            ]),
            (self.env._("Elections"), [
                (self.env._("Small Business Relief"), yes_no[bool(self.sbr_elected)]),
                (self.env._("Qualifying Free Zone Person"), yes_no[bool(self.qfzp)]),
                (self.env._("Realisation basis"), yes_no[bool(self.realisation_basis)]),
                (self.env._("Foreign permanent establishment exemption"), yes_no[bool(self.foreign_pe_exemption)]),
            ]),
            (self.env._("Adjustments"), [(line.name, line.amount) for line in self.line_ids]
             + [(self.env._("Total adjustments"), self.adjustments_total)]),
            (self.env._("Interest limitation"), [
                (self.env._("Net interest expenditure"), self.net_interest),
                (self.env._("Tax EBITDA"), self.tax_ebitda),
                (self.env._("Deductible interest limit"), self.interest_capacity),
                (self.env._("Interest disallowed"), self.interest_disallowed),
                (self.env._("Interest brought forward deducted"), self.interest_used),
                (self.env._("Disallowed interest carried forward"), self.interest_cf),
            ]),
            (self.env._("Taxable income and tax"), [
                (self.env._("Taxable income before losses"), self.adjusted_income),
                (self.env._("Tax losses brought forward"), self.losses_bf),
                (self.env._("Tax losses used"), self.losses_used),
                (self.env._("Tax losses carried forward"), self.losses_cf),
                (self.env._("Taxable income"), self.taxable_income),
                (self.env._("Corporate tax"), self.tax_before_credit),
                (self.env._("Foreign tax credit used"), self.credit_used),
                (self.env._("Corporate tax payable"), self.tax_payable),
            ]),
        ]

    def action_export_xlsx(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        filename = '%s.xlsx' % (self.name or 'corporate_tax').replace(' ', '_')
        self.write({'xlsx_file': BinaryBytes(ct_file.build_xlsx(self._om_file_data()), filename),
                    'xlsx_filename': filename})
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/web/content/om.l10n.ae.ct.return/%s/xlsx_file/%s?download=true' % (self.id, filename)}

    def action_file(self):
        for record in self:
            if not record.compute_date:
                raise UserError(self.env._("Compute the return before marking it as filed."))
            if not record.fta_reference or not record.filing_date:
                raise UserError(self.env._("Give the FTA reference and the filing date of the return first."))
        self.write({'state': 'filed'})
        return True

    def action_draft(self):
        if not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(self.env._("Only accounting administrators can reset a filed return to draft."))
        self.write({'state': 'draft'})
        return True

    def write(self, vals):
        locked = set(vals) - {'state', 'fta_reference', 'filing_date', 'message_main_attachment_id',
                              'provision_move_id', 'xlsx_file', 'xlsx_filename'}
        if locked and any(record.state == 'filed' for record in self) and vals.get('state') != 'draft':
            raise UserError(self.env._("A filed return cannot be changed: reset it to draft first."))
        return super().write(vals)

    def unlink(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(self.env._("A filed return cannot be deleted: reset it to draft first."))
        return super().unlink()


class OmL10nAeCtReturnLine(models.Model):
    """An adjustment of the corporate tax return: computed from a category (the books) or added by hand. A line
    changed by hand keeps its amount when the return is computed again; the amount from the books stays next to
    it."""
    _name = 'om.l10n.ae.ct.return.line'
    _description = 'UAE Corporate Tax Adjustment'
    _order = 'sequence, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.ae.ct.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    sequence = fields.Integer(default=500)
    category_id = fields.Many2one('om.l10n.ae.ct.category', string="Category", ondelete='restrict')
    code = fields.Char(readonly=True, help="A line the return computes itself (interest limitation).")
    name = fields.Char(string="Adjustment", required=True)
    amount = fields.Monetary(string="Amount", help="Positive adds to the taxable income, negative deducts.")
    computed_amount = fields.Monetary(string="From the Books", readonly=True)
    is_manual = fields.Boolean(string="Edited", readonly=True,
                               help="Added or changed by hand: kept when the return is computed again.")
    note = fields.Char(string="Note")
    difference = fields.Monetary(string="Difference to Books", compute='_compute_difference')

    @api.depends('amount', 'computed_amount')
    def _compute_difference(self):
        for line in self:
            line.difference = line.amount - line.computed_amount

    def _om_check_editable(self):
        if not self.env.context.get('om_ae_ct_compute') and any(line.state == 'filed' for line in self):
            raise UserError(self.env._("A filed return cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('om_ae_ct_compute'):
            vals_list = [{**vals, 'is_manual': True} for vals in vals_list]
        lines = super().create(vals_list)
        lines._om_check_editable()
        return lines

    def write(self, vals):
        self._om_check_editable()
        if not self.env.context.get('om_ae_ct_compute') and 'amount' in vals:
            vals = {**vals, 'is_manual': True}
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()

    def action_reset_to_books(self):
        for line in self:
            line._om_check_editable()
            line.with_context(om_ae_ct_compute=True).write({'amount': line.computed_amount, 'is_manual': False})
        return True


class OmL10nAeCtRelatedLine(models.Model):
    """The transactions of a tax period with a related party or a connected person."""
    _name = 'om.l10n.ae.ct.related.line'
    _description = 'UAE Corporate Tax Related Party Transactions'
    _order = 'return_id, partner_id'

    return_id = fields.Many2one('om.l10n.ae.ct.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    date_to = fields.Date(related='return_id.date_to', store=True, string="Period End")
    partner_id = fields.Many2one('res.partner', string="Partner", required=True)
    kind = fields.Selection([('related', 'Related Party'), ('connected', 'Connected Person')], string="Kind")
    relationship = fields.Char()
    income = fields.Monetary(string="Income", help="Income from the partner in the period.")
    expense = fields.Monetary(string="Expenses", help="Expenses and payments to the partner in the period.")
    total = fields.Monetary(compute='_compute_total', store=True)

    @api.depends('income', 'expense')
    def _compute_total(self):
        for line in self:
            line.total = line.income + line.expense

    def action_open_items(self):
        self.ensure_one()
        record = self.return_id
        domain = Domain([
            ('company_id', 'in', record._om_companies().ids), ('parent_state', '=', 'posted'),
            ('date', '>=', record.date_from), ('date', '<=', record.date_to),
            ('partner_id', 'child_of', self.partner_id.id),
            ('account_id.internal_group', 'in', ('income', 'expense'))])
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move.line', 'view_mode': 'list,form',
                'name': self.partner_id.display_name, 'domain': list(domain)}
