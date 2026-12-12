from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

from .syscohada import BILAN_ASSETS, FIXED_ASSET_LINES, LABELS, PARTNER_PREFIXES, bilan_side

_lt = LazyTranslate(__name__)

FIXED_ROWS = [row for row in BILAN_ASSETS if row[1] in FIXED_ASSET_LINES + ('AD', 'AI', 'AQ', 'AZ')]
FIXED_COLUMNS = ('gross_open', 'gross_add', 'gross_out', 'gross_close', 'dep_open', 'dep_add', 'dep_out',
                 'dep_close', 'net')

RECEIVABLE_LINES = ('BH', 'BI', 'BJ')
PAYABLE_LINES = ('DI', 'DJ', 'DK', 'DM')
MATURITY_ROWS = [
    ('title', 'h_receivables', LABELS['h_receivables'], 0, None),
] + [('line', key, LABELS[key], 1, None) for key in RECEIVABLE_LINES] + [
    ('total', 'T_receivables', LABELS['T_receivables'], 0, RECEIVABLE_LINES),
    ('title', 'h_payables', LABELS['h_payables'], 0, None),
] + [('line', key, LABELS[key], 1, None) for key in PAYABLE_LINES] + [
    ('total', 'T_payables', LABELS['T_payables'], 0, PAYABLE_LINES),
]
MATURITY_COLUMNS = ('total', 'lt1', 'y1_2', 'gt2')


class OmL10nOhadaFixedAssetNote(models.AbstractModel):
    """Notes 3A and 3C: the fixed assets of the Bilan, gross (opening, increases, decreases, closing) and their
    depreciation and impairment (opening, charges, reversals and disposals, closing), from the movements of the
    accounts of classes 2, 28 and 29 in the period."""
    _name = 'om.l10n.ohada.fixed.asset.note'
    _inherit = 'om.l10n.ohada.report'
    _description = 'SYSCOHADA Note: Fixed Assets'

    _report_name = 'Note: Fixed Assets (3A, 3C)'
    _report_description = _lt("Gross fixed assets and their depreciation: opening, movements and closing.")
    _report_sequence = 64
    _report_icon = 'domain'

    @api.model
    def _om_report_title(self):
        return self.env._("Note: Fixed Assets (3A, 3C)")

    @api.model
    def _om_get_columns(self, options):
        gross = self.env._("Gross value (note 3A)")
        depreciation = self.env._("Depreciation and impairment (note 3C)")
        return [{'key': 'ref', 'label': self.env._("REF"), 'type': 'char'}] + [
            {'key': key, 'label': label, 'type': 'monetary', 'group': group, 'drill': True}
            for key, label, group in (
                ('gross_open', self.env._("Opening"), gross),
                ('gross_add', self.env._("Increases"), gross),
                ('gross_out', self.env._("Decreases"), gross),
                ('gross_close', self.env._("Closing"), gross),
                ('dep_open', self.env._("Opening"), depreciation),
                ('dep_add', self.env._("Charges"), depreciation),
                ('dep_out', self.env._("Reversals and disposals"), depreciation),
                ('dep_close', self.env._("Closing"), depreciation),
                ('net', self.env._("Net value"), False),
            )
        ]

    @api.model
    def _ohada_compute(self, options):
        date_from, date_to = options['date_from'], options['date_to']
        report = self._om_prepare(options)
        mapping = self._ohada_mapping()
        base = report._odr_domain(options)
        Account = self.env['account.account']
        opening = report._odr_grouped_sums(base + [('date', '<', date_from)], ['account_id'])
        moves = report._odr_grouped_sums(base + [('date', '>=', date_from), ('date', '<=', date_to)],
                                         ['account_id'])
        values = {key: dict.fromkeys(FIXED_COLUMNS, 0.0) for key in FIXED_ASSET_LINES}
        parts = {}
        unmapped = []
        for account in Account.browse({key[0] for key in list(opening) + list(moves) if key[0]}):
            if mapping.is_earnings(account) or account.account_type == 'off_balance':
                continue
            rule, source = mapping.rule(account, report._odr_account_code(account))
            if isinstance(rule, tuple):
                continue
            line, _sep, column = rule.partition(':')
            if line not in FIXED_ASSET_LINES:
                continue
            if source == 'type':
                unmapped.append(account)
            start = opening.get((account.id,), {}).get('balance', 0.0)
            flows = moves.get((account.id,), {'debit': 0.0, 'credit': 0.0, 'balance': 0.0})
            if column == 'A':
                amounts = {'dep_open': -start, 'dep_add': flows['credit'], 'dep_out': flows['debit'],
                           'dep_close': -start - flows['balance'], 'net': start + flows['balance']}
            else:
                amounts = {'gross_open': start, 'gross_add': flows['debit'], 'gross_out': flows['credit'],
                           'gross_close': start + flows['balance'], 'net': start + flows['balance']}
            for key, amount in amounts.items():
                values[line][key] += amount
            report._ohada_add_part(parts, line, 'acc-%s' % account.id, report._odr_account_name(account), amounts,
                                   [('account_id', '=', account.id)])
        self._ohada_totals(FIXED_ROWS, values, FIXED_COLUMNS)
        return {
            'values': values,
            'names': {row[1]: str(row[2]) for row in FIXED_ROWS},
            'periods': [{'parts': parts, 'domain': [('date', '<=', date_to)]}],
            'column_periods': dict.fromkeys(FIXED_COLUMNS, 0),
            'unmapped': sorted({account.id for account in unmapped}),
        }

    @api.model
    def _ohada_part_values(self, index, line_key, part):
        return dict(part['values'])

    @api.model
    def _om_compute(self, options):
        data = self._ohada_compute(options)
        tree = self._ohada_tree(FIXED_ROWS, data, options, notes={})
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _ohada_extra_notices(self, options):
        return self._ohada_unmapped_notice(self._om_compute_cached(options))

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "%(layout)s Movements of the fixed asset accounts (classes 2, 28 and 29) in the period. Amounts in "
            "%(currency)s.", layout=self._ohada_layout_note(), currency=self._om_currency().name)}


class OmL10nOhadaMaturityNote(models.AbstractModel):
    """Receivables and payables by maturity at a date: the gross amounts of the Bilan lines BH, BI, BJ and DI,
    DJ, DK, DM split into up to one year, one to two years and more than two years from the due dates of the
    journal items. Payments settle the items due first; an item without due date is due within a year."""
    _name = 'om.l10n.ohada.maturity.note'
    _inherit = 'om.l10n.ohada.report'
    _description = 'SYSCOHADA Note: Receivables and Payables by Maturity'

    _report_name = 'Note: Receivables and Payables by Maturity'
    _report_description = _lt("Receivables and payables due within one year, in one to two years and later.")
    _report_sequence = 65
    _report_icon = 'event'
    _report_date_mode = 'as_of'

    @api.model
    def _om_report_title(self):
        return self.env._("Note: Receivables and Payables by Maturity")

    @api.model
    def _om_get_columns(self, options):
        return self._ohada_ref_columns() + [
            {'key': 'total', 'label': self.env._("Gross amount"), 'type': 'monetary', 'drill': True,
             'optional': False},
            {'key': 'lt1', 'label': self.env._("Up to 1 year"), 'type': 'monetary', 'drill': True},
            {'key': 'y1_2', 'label': self.env._("1 to 2 years"), 'type': 'monetary', 'drill': True},
            {'key': 'gt2', 'label': self.env._("More than 2 years"), 'type': 'monetary', 'drill': True},
        ]

    @api.model
    def _om_subtitle(self, options):
        return self.env._("As of %s", self._om_format_date(fields.Date.to_date(options['date_to'])))

    @api.model
    def _ohada_bucket(self, maturity, limits):
        if not maturity or maturity <= limits[0]:
            return 'lt1'
        return 'y1_2' if maturity <= limits[1] else 'gt2'

    @api.model
    def _ohada_compute(self, options):
        date_to = fields.Date.to_date(options['date_to'])
        limits = (date_to + relativedelta(years=1), date_to + relativedelta(years=2))
        report = self._om_prepare({**options, 'date_from': False})
        mapping = self._ohada_mapping()
        base = report._odr_domain(options) + [('date', '<=', fields.Date.to_string(date_to))]
        Account = self.env['account.account']
        sums = report._odr_grouped_sums(base, ['account_id', 'partner_id', 'date_maturity:day'])
        groups = {}
        for (account_id, partner_id, maturity), amounts in sums.items():
            groups.setdefault((account_id, partner_id), []).append((maturity, amounts['balance']))
        values = {key: dict.fromkeys(MATURITY_COLUMNS, 0.0) for key in RECEIVABLE_LINES + PAYABLE_LINES}
        parts = {}
        by_account = {}
        for (account_id, partner_id), items in groups.items():
            account = Account.browse(account_id)
            code = report._odr_account_code(account)
            if (code.startswith(PARTNER_PREFIXES)
                    or account.account_type in ('asset_receivable', 'liability_payable')):
                by_account[(account_id, partner_id)] = items
            else:
                by_account.setdefault((account_id, None), []).extend(items)
        for (account_id, partner_id), items in by_account.items():
            account = Account.browse(account_id)
            if mapping.is_earnings(account) or account.account_type == 'off_balance':
                continue
            total = sum(balance for _m, balance in items)
            if report._om_currency().is_zero(total):
                continue
            rule, _source = mapping.rule(account, report._odr_account_code(account))
            line, column = bilan_side(rule, total)
            if line not in values or column == 'depreciation':
                continue
            amounts = dict.fromkeys(MATURITY_COLUMNS, 0.0)
            sign = 1 if total >= 0 else -1
            remaining = abs(total)
            # the payments settle the items due first: what is left are the items due last
            for maturity, balance in sorted(items, key=lambda item: item[0] or date_to, reverse=True):
                if remaining <= 0 or sign * balance <= 0:
                    continue
                taken = min(remaining, sign * balance)
                amounts[self._ohada_bucket(maturity, limits)] += taken
                remaining -= taken
            amounts['lt1'] += remaining
            amounts['total'] = abs(total)
            for key, amount in amounts.items():
                values[line][key] += amount
            key, domain = report._ohada_account_part(account, partner_id)
            report._ohada_add_part(parts, line, key, report._odr_account_name(account), amounts, domain)
        self._ohada_totals(MATURITY_ROWS, values, MATURITY_COLUMNS)
        return {
            'values': values,
            'names': {row[1]: str(row[2]) for row in MATURITY_ROWS},
            'periods': [{'parts': parts, 'domain': [('date', '<=', fields.Date.to_string(date_to))]}],
            'column_periods': dict.fromkeys(MATURITY_COLUMNS, 0),
        }

    @api.model
    def _ohada_part_values(self, index, line_key, part):
        return dict(part['values'])

    @api.model
    def _om_compute(self, options):
        data = self._ohada_compute(options)
        tree = self._ohada_tree(MATURITY_ROWS, data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "%(layout)s Gross amounts, before impairment; payments settle the items due first. Amounts in "
            "%(currency)s.", layout=self._ohada_layout_note(), currency=self._om_currency().name)}
