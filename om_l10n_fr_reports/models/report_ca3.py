from odoo import api, models
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.accounting_pdf_reports.report.report_tax_grid import _Evaluator

from .pcg import CA3

_lt = LazyTranslate(__name__)

TAX_REPORT = 'l10n_fr_account.tax_report'
# line 22 of the form: the credit of line 27 of the previous return
CARRIED_CREDIT = ('box_22', '_applied_carryover_balance')


class _Ca3Evaluator(_Evaluator):
    """ The figures of the French tax report, line 22 brought in from the closings of the previous periods """

    def __init__(self, env, report, options, carried_credit=0.0):
        super().__init__(env, report, options)
        self.carried_credit = carried_credit
        self.carried_expression = self.by_code.get((report.id, *CARRIED_CREDIT))

    def _external_engine(self, expression):
        value = super()._external_engine(expression)
        if expression == self.carried_expression and not value:
            return self.carried_credit
        return value


class OmL10nFrCa3(models.AbstractModel):
    """CA3: the lines of the French VAT return 3310-CA3, the bases and the VAT of each rate, the deductible VAT,
    the credit or the VAT due, with the figures of the French tax report of the localization (its tax grids and
    its formulas, in whole euros). A help to fill the official form: nothing is filed.

    A VAT return is filed per company: the report shows the company of the switcher with its branches.
    """
    _name = 'om.l10n.fr.ca3'
    _inherit = 'om.l10n.fr.report'
    _description = 'French VAT Return (CA3)'

    _report_name = 'VAT Return (CA3)'
    _report_description = _lt("The lines of the 3310-CA3 VAT return, from the French tax grids.")
    _report_sequence = 52
    _report_icon = 'fact_check'
    _report_default_preset = 'last_month'
    _report_rounding = False

    @api.model
    def _om_report_title(self):
        return self.env._("VAT Return (CA3)")

    @api.model
    def _fr_tax_report(self):
        return self.env.ref(TAX_REPORT, raise_if_not_found=False) or self.env['account.report']

    @api.model
    def _fx_companies(self):
        # one company and its branches: the return of the company of the switcher
        company = self.env.company
        if not self._fr_is_french(company):
            return self.env['res.company']
        return self.env['res.company'].browse(self.env['account.move.line']._branch_ids(company.ids))

    @api.model
    def _om_notice(self, options):
        company = self.env.company
        if not self._fr_is_french(company):
            return self.env._(
                "The CA3 return follows the French tax grids: %(company)s does not use the French chart of "
                "accounts. Choose a company with a French chart of accounts in the company switcher.",
                company=company.name)
        notices = [self.env._(
            "A help to fill the official 3310-CA3 form on impots.gouv.fr: amounts in whole euros, as the form "
            "asks; nothing is filed from here.")]
        if self.env.companies - self._fx_companies():
            notices.append(self.env._(
                "A VAT return is filed per company: this one is for %(company)s (with its branches) only.",
                company=company.name))
        return ' '.join(notices)

    @api.model
    def _om_currency(self):
        return self.env.company.currency_id

    @api.model
    def _om_choices_meta(self):
        # the return is in the currency of the company: no other currency
        return [choice for choice in super()._om_choices_meta() if choice['key'] != 'presentation_currency']

    @api.model
    def _om_filters(self):
        return self._odr_filters('journal_ids')

    @api.model
    def _om_get_columns(self, options):
        return [
            {'key': 'base', 'label': self.env._("Base (excl. VAT)"), 'type': 'monetary', 'drill': True},
            {'key': 'tax', 'label': self.env._("VAT"), 'type': 'monetary', 'drill': True, 'optional': False},
        ]

    @api.model
    def _om_name_label(self, options):
        return self.env._("Line of the form")

    # ------------------------------------------------------------------
    # Figures
    # ------------------------------------------------------------------

    @api.model
    def _fr_evaluator(self, options):
        report = self._fr_tax_report()
        return _Ca3Evaluator(self.env, report, {
            'date_from': options['date_from'], 'date_to': options['date_to'],
            'target_move': options.get('target_move', 'posted'),
            'used_context': {'company_id': self.env.company.id, 'journal_ids': options.get('journal_ids') or []},
        }, carried_credit=self._fr_carried_credit(options))

    @api.model
    def _fr_carried_credit(self, options):
        """The VAT credit the closings of the previous periods carry forward to this return (line 22), when the
        company carries its credit: what the Close Tax Period of the period brings in, the debit balance of the
        Tax Receivable Account at the end of the period without its tax lines and without the closings of the
        period itself."""
        company = self.env.company
        account = company.om_tax_receivable_account_id
        if not company.om_tax_carry_credit or not account:
            return 0.0
        [balance] = self.env['account.move.line']._read_group([
            ('company_id', '=', company.id), ('account_id', '=', account.id), ('parent_state', '=', 'posted'),
            ('date', '<=', options['date_to']), ('tax_line_id', '=', False),
            '|', ('move_id.om_tax_closing_date', '=', False),
            ('move_id.om_tax_closing_date', '<', options['date_from']),
        ], [], ['balance:sum'])[0]
        return max(balance or 0.0, 0.0)

    @api.model
    def _fr_compute(self, options):
        report = self._fr_tax_report()
        values = {}
        names = {}
        if report and self._fr_is_french(self.env.company):
            # the journal items are read from the database: write the pending changes first
            self.env.flush_all()
            evaluator = self._fr_evaluator(options)
            for _kind, key, label, _level, base_code, tax_code, _shown in CA3:
                names[key] = str(label)
                values[key] = {
                    'base': evaluator._term(report.id, base_code, 'balance') if base_code else False,
                    'tax': evaluator._term(report.id, tax_code, 'balance') if tax_code else False,
                }
        return {'values': values, 'names': names}

    @api.model
    def _om_compute(self, options):
        data = self._fr_compute(options)
        hide_zero = options.get('hide_zero')
        currency = self._om_currency()
        tree = []
        if data['values']:
            for kind, key, label, level, base_code, tax_code, shown in CA3:
                name = str(label)
                node_id = 'l-%s' % key
                if kind == 'title':
                    line = self._om_line(node_id, name, {}, level=level, kind='section')
                    tree.append(self._odr_node(node_id, name, line))
                    continue
                values = data['values'][key]
                empty = all(currency.is_zero(value or 0.0) for value in values.values())
                if hide_zero and empty and not shown:
                    continue
                drill = bool(self._fr_line_tags(base_code) or self._fr_line_tags(tax_code))
                line = self._om_line(node_id, name, values, level=level,
                                     kind='group' if kind == 'total' else 'leaf', drill=drill)
                tree.append(self._odr_node(node_id, name, line))
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    # ------------------------------------------------------------------
    # Journal items behind a figure
    # ------------------------------------------------------------------

    @api.model
    def _fr_line_tags(self, code):
        """The tax grids (tags) a line of the French tax report adds up, through any of its expressions."""
        report = self._fr_tax_report()
        if not code or not report:
            return self.env['account.account.tag']
        line = report.line_ids.filtered(lambda report_line: report_line.code == code)[:1]
        country = (report.country_id or self.env.company.account_fiscal_country_id).id
        Tag = self.env['account.account.tag']
        tags = Tag
        for expression in line.expression_ids.filtered(lambda expression: expression.engine == 'tax_tags'):
            tags |= Tag._get_tax_tags(expression.formula, country)
        return tags

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        key = (line_id or '').partition('|')[0]
        key = key[2:] if key.startswith('l-') else key
        row = next((row for row in CA3 if row[1] == key), None)
        if not row or column_key not in ('base', 'tax'):
            return False
        code = row[4] if column_key == 'base' else row[5]
        tags = self._fr_line_tags(code)
        if not tags:
            return False
        domain = self._fr_evaluator(options)._domain('strict_range') & Domain('tax_tag_ids', 'in', tags.ids)
        return self._odr_journal_items_action(list(domain), str(row[2]))

    @api.model
    def _om_line_action(self, options, line_id):
        return self._om_cell_action(options, line_id, 'tax') or self._om_cell_action(options, line_id, 'base')

    # ------------------------------------------------------------------
    # Tax closing: the taxes of the company of the return
    # ------------------------------------------------------------------

    @api.model
    def _fr_tax_company(self):
        company = self.env.company
        return company if self._fr_is_french(company) else False

    @api.model
    def _om_report_buttons(self, options):
        return super()._om_report_buttons(options) + self._odr_tax_closing_button(options, self._fr_tax_company())

    @api.model
    def _om_report_button_action(self, options, key):
        if key == 'tax_closing':
            return self._odr_tax_closing_action(options, self._fr_tax_company())
        return super()._om_report_button_action(options, key)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "Help to fill the 3310-CA3 VAT return, from the tax grids of the French localization. Check the "
            "figures before filing them on impots.gouv.fr: nothing is filed from here.")}
