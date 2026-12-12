"""Balance de 8 columnas (balance tributario): the working balance Chilean accountants and the SII ask for, in the
customary layout: for every account, its sums (débitos, créditos), its balance (deudor, acreedor), then the balance
placed in the inventory (activo, pasivo) for the accounts of the statement of financial position, or in the result
(pérdidas, ganancias) for the income and expense accounts; a last line puts the result of the period on the side
that balances the two pairs (utilidad: pasivo and pérdidas; pérdida: activo and ganancias), so each pair of columns
adds up to the same total.

There is no official form: this follows the customary layout. The sums of an account are those of the period plus
its balance at the start of the period on its own side, as an opening entry would carry it (our reading for books
that do not post an opening entry: with an opening entry, the same figures).
"""
from odoo import api, models
from odoo.tools.translate import LazyTranslate

from odoo.addons.om_dynamic_reports.models.report_trial_balance import EMPTY

_lt = LazyTranslate(__name__)

KEYS = ('sum_debit', 'sum_credit', 'debtor', 'creditor', 'asset', 'liability', 'loss', 'gain')
RESULT_GROUPS = ('income', 'expense')


class OmL10nClBalance8(models.AbstractModel):
    _name = 'om.l10n.cl.balance8'
    _inherit = 'om.dynamic.report.trial.balance'
    _description = 'Chile Balance de 8 Columnas'

    _report_name = 'Balance de 8 Columnas'
    _report_description = _lt("Sums, balances, inventory and result of every account, in the customary Chilean "
                              "layout of the balance tributario.")
    _report_section = 'chile'
    _report_sequence = 70
    _report_icon = 'table_view'
    _report_compare = False
    _odr_horizontal = False

    @api.model
    def _om_sections(self):
        return {**super()._om_sections(), 'chile': self.env._("Chile")}

    @api.model
    def _om_report_title(self):
        return self.env._("Balance de 8 Columnas")

    @api.model
    def _om_filters(self):
        return self._odr_filters('journal_ids', 'account_ids', 'account_tag_ids', 'analytic_account_ids')

    @api.model
    def _om_toggles(self):
        return []

    @api.model
    def _om_choices(self):
        return [
            self._odr_target_move_choice(),
            {'key': 'display_account', 'label': self.env._("Accounts"), 'default': 'movement', 'choices': [
                ['movement', self.env._("With balance or movements")],
                ['not_zero', self.env._("With closing balance not zero")],
            ]},
            self._odr_hierarchy_choice(),
        ]

    @api.model
    def _om_get_columns(self, options):
        groups = (
            (self.env._("Sums"), (('sum_debit', self.env._("Debits")), ('sum_credit', self.env._("Credits")))),
            (self.env._("Balances"), (('debtor', self.env._("Debtor")), ('creditor', self.env._("Creditor")))),
            (self.env._("Inventory"), (('asset', self.env._("Assets")), ('liability', self.env._("Liabilities")))),
            (self.env._("Result"), (('loss', self.env._("Losses")), ('gain', self.env._("Gains")))),
        )
        return [{'key': key, 'label': label, 'type': 'monetary', 'group': group, 'drill': key.startswith('sum_')}
                for group, keys in groups for key, label in keys]

    # ------------------------------------------------------------------
    # Figures
    # ------------------------------------------------------------------

    @api.model
    def _cl_values(self, initial, period, result_account):
        """The eight columns of an account from its initial and period sums."""
        opening = initial['balance']
        sum_debit = period['debit'] + max(opening, 0.0)
        sum_credit = period['credit'] + max(-opening, 0.0)
        balance = sum_debit - sum_credit
        debtor, creditor = max(balance, 0.0), max(-balance, 0.0)
        values = dict.fromkeys(KEYS, 0.0)
        values.update(sum_debit=sum_debit, sum_credit=sum_credit, debtor=debtor, creditor=creditor)
        if result_account:
            values.update(loss=debtor, gain=creditor)
        else:
            values.update(asset=debtor, liability=creditor)
        return values

    @api.model
    def _odr_tree(self, options):
        currency = self._om_currency()
        by_account, undistributed = self._odr_period_figures(options)
        Account = self.env['account.account'].with_context(active_test=False)
        accounts = Account.browse(list(by_account)).sorted(self._odr_account_sort)
        leaves = []
        for account in accounts:
            initial, period = by_account[account.id]
            values = self._cl_values(initial, period, account.internal_group in RESULT_GROUPS)
            if options.get('display_account') == 'not_zero':
                shown = not currency.is_zero(values['debtor'] - values['creditor'])
            else:
                shown = any(not currency.is_zero(values[key]) for key in KEYS)
            if shown:
                leaves.append((account, values))
        tree = self._odr_group_accounts(
            leaves, options, lambda account, values, parent_id, level:
            self._odr_account_node(account, values, options, parent_id, level), list(KEYS))
        if not currency.is_zero(undistributed):
            values = self._cl_values({**EMPTY, 'balance': undistributed}, EMPTY, False)
            name = self.env._("Undistributed Profits/Losses")
            tree.append(self._odr_node('undistributed', name, self._om_line(
                'undistributed', name, values, kind='leaf',
                help=self.env._("The income and expense of the previous fiscal years."))))
            leaves.append((False, values))
        if not leaves:
            return [], False
        totals = {key: sum(values[key] for _account, values in leaves) for key in KEYS}
        result = currency.round(totals['gain'] - totals['loss'])
        if not currency.is_zero(result):
            values = dict.fromkeys(KEYS, 0.0)
            if result > 0:
                values.update(loss=result, liability=result)
                name = self.env._("Profit for the period")
            else:
                values.update(gain=-result, asset=-result)
                name = self.env._("Loss for the period")
            tree.append(self._odr_node('result', name, self._om_line(
                'result', name, values, kind='leaf',
                help=self.env._("The result of the period, on the side that balances the inventory and the "
                                "result columns."))))
            for key in KEYS:
                totals[key] += values[key]
        return tree, totals

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        """The journal items behind the sums: those of the period, and before it for the opening balance."""
        if column_key not in ('sum_debit', 'sum_credit'):
            return False
        return super()._om_cell_action(options, line_id, 'end_balance')
