from odoo import api, models

from .ifrs_sa import SaudiLayout


class OmIfrsReport(models.AbstractModel):
    _inherit = 'om.ifrs.report'

    @api.model
    def _ifrs_layouts(self):
        return [*super()._ifrs_layouts(), SaudiLayout]

    @api.model
    def _ifrs_label_modules(self):
        modules = super()._ifrs_label_modules()
        # the Saudi wording of the Arabic labels first
        return ['om_l10n_sa_reports', *modules] if self._ifrs_layout() is SaudiLayout else modules

    @api.model
    def _ifrs_unit_labels(self):
        labels = super()._ifrs_unit_labels()
        if self._ifrs_layout() is SaudiLayout:
            labels.update(decimals=self.env._("In riyals and halalas"), units=self.env._("In riyals"))
        return labels

    @api.model
    def _ifrs_unit_label(self, options):
        if self._ifrs_layout() is SaudiLayout and (options.get('amount_unit') or 'decimals') == 'units':
            return self.env._("Amounts in %(currency)s, rounded to the riyal", currency=self._om_currency().name)
        return super()._ifrs_unit_label(options)

    @api.model
    def _om_sa_financial_data(self, company, date_from, date_to):
        """The figures of ``company`` (and its branches) the zakat base starts from, in the company currency: those
        of ``_om_ifrs_figures`` with 'profit_before_zakat', the profit before zakat and income tax of the period (a
        profit is positive)."""
        figures = self._om_ifrs_figures(company, date_from, date_to)
        return {**figures, 'profit_before_zakat': figures['profit_before_tax']}


class OmIfrsEquity(models.AbstractModel):
    _inherit = 'om.ifrs.equity'

    @api.model
    def _om_toggles(self):
        if self._ifrs_layout() is SaudiLayout:
            return [{'key': 'hide_zero', 'label': self.env._("Hide empty lines"), 'default': True,
                     'help': self.env._("Movements without amount in any column are not shown; the balances and "
                                        "the total comprehensive income are always shown.")}]
        return super()._om_toggles()

    @api.model
    def _ifrs_equity_movements(self, layout, flows, flow_parts, plain_start, plain_end):
        """The Saudi movements: the other comprehensive income in the retained earnings, the transfer to the
        statutory reserve taken from the retained earnings, the other changes of the reserves and of the retained
        earnings as other movements."""
        if layout is not SaudiLayout:
            return super()._ifrs_equity_movements(layout, flows, flow_parts, plain_start, plain_end)
        start, end, end_parts = plain_start[0], plain_end[0], plain_end[1]
        profit_categories = [category for category in flows if category not in layout.OCI_CATEGORIES]

        def change(category):
            return -(end.get(category, 0.0) - start.get(category, 0.0))

        statutory = change('statutory_reserve')
        movements = {
            'profit': {'retained_earnings': -sum(flows[category] for category in profit_categories)},
            'oci': {'retained_earnings': -sum(flows.get(category, 0.0) for category in layout.OCI_CATEGORIES)},
            'capital': {'share_capital': change('share_capital')},
            'statutory': {'statutory_reserve': statutory, 'retained_earnings': -statutory},
            'dividends': {'retained_earnings': change('dividends')},
            'other': {'other_reserves': change('other_reserves'),
                      'retained_earnings': change('retained_earnings') + statutory},
        }
        domains = {
            'profit': {'retained_earnings': self._ifrs_cell_domain(flow_parts, profit_categories)},
            'oci': {'retained_earnings': self._ifrs_cell_domain(flow_parts, layout.OCI_CATEGORIES)},
            'capital': {'share_capital': self._ifrs_cell_domain(end_parts, ('share_capital',))},
            'statutory': {'statutory_reserve': self._ifrs_cell_domain(end_parts, ('statutory_reserve',))},
            'dividends': {'retained_earnings': self._ifrs_cell_domain(end_parts, ('dividends',))},
            'other': {key: self._ifrs_cell_domain(end_parts, (key,)) for key in ('other_reserves', 'retained_earnings')},
        }
        return movements, domains
