import json
from datetime import date
from unittest.mock import patch

from odoo import fields
from odoo.tests import TransactionCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingHttpCommon

# Opens the dashboards in the browser and, for each company setting, reads the Fiscal Year option of the date
# filters, which Odoo hides when it is not available or when the fiscal year is the calendar year. Each check loads
# the dashboard again with a loader of its own, after the setting is written.
CHECK_FISCAL_YEAR_JS = """
(async () => {
    const { globalFilterDateRegistry } = odoo.loader.modules.get("@spreadsheet/global_filters/helpers");
    const { DashboardLoader } = odoo.loader.modules.get(
        "@spreadsheet_dashboard/bundle/dashboard_action/dashboard_loader_service");
    const env = odoo.__WOWL_DEBUG__.root.env;
    const option = globalFilterDateRegistry.get("fiscal_year");
    const errors = [];
    for (const { values, expected } of %(checks)s) {
        // a plain call: the web client reloads the page when it writes a company itself
        await fetch("/web/dataset/call_kw/res.company/write", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ jsonrpc: "2.0", method: "call", params: {
                model: "res.company", method: "write", args: [[%(company_id)s], values], kwargs: {} } }),
        });
        const loader = new DashboardLoader(env, env.services.orm, env.services.geo_json_service);
        await loader.load();
        const dashboard = loader.getDashboard(%(dashboard_id)s);
        await dashboard.promise;
        const getters = dashboard.model.getters;
        const found = option.shouldBeHidden(getters) ? "hidden" : (() => {
            const { from, to } = option.getDateRange(
                luxon.DateTime.now(), { type: "fiscal_year", offset: 0 }, 0, getters);
            return [from.toISODate(), to.toISODate()];
        })();
        if (JSON.stringify(found) !== JSON.stringify(expected)) {
            errors.push(`Fiscal Year: ${JSON.stringify(found)}, expected ${JSON.stringify(expected)}`);
        }
    }
    if (errors.length) {
        console.error(errors.join("; "));
    } else {
        console.log("test successful");
    }
})();
"""


@tagged('post_install', '-at_install')
class TestFiscalYearData(TransactionCase):
    """ The current fiscal year in the data of the dashboards, for the Fiscal Year option of the date filters. """

    def _fiscal_year(self):
        dashboard = self.env.ref('om_spreadsheet_account.dashboard_balance_sheet')
        data = json.loads(dashboard._get_serialized_readonly_dashboard())
        return data['current_fiscal_year_start'], data['current_fiscal_year_end']

    def test_the_fiscal_year_of_the_company(self):
        # a new company: the fiscal year records of om_fiscal_year, when it is installed, come before the setting
        company = self.env['res.company'].create({'name': 'Fiscal Year Setting'})
        self.env.user.company_ids |= company
        self.env = self.env(context=dict(self.env.context, allowed_company_ids=[company.id]))
        self.env.company.write({'fiscalyear_last_day': 31, 'fiscalyear_last_month': '3'})
        dates = self.env.company.compute_fiscalyear_dates(fields.Date.context_today(self.env.user))
        self.assertEqual((dates['date_from'].month, dates['date_to'].month), (4, 3))
        self.assertEqual(self._fiscal_year(), (fields.Date.to_string(dates['date_from']),
                                               fields.Date.to_string(dates['date_to'])))

    def test_the_fiscal_year_of_compute_fiscalyear_dates(self):
        def compute_fiscalyear_dates(company, current_date):
            return {'date_from': date(2025, 4, 1), 'date_to': date(2025, 12, 31)}

        with patch.object(type(self.env['res.company']), 'compute_fiscalyear_dates', compute_fiscalyear_dates):
            self.assertEqual(self._fiscal_year(), ('2025-04-01', '2025-12-31'))


@tagged('post_install', '-at_install')
class TestFiscalYearFilterInBrowser(AccountTestInvoicingHttpCommon):

    def test_the_fiscal_year_option(self):
        """ The option gives the fiscal year of the company, and is hidden for a calendar year. """
        self.env.ref('base.user_admin').write({
            'company_id': self.env.company.id, 'company_ids': [(6, 0, self.env.company.ids)],
            'group_ids': [(4, self.env.ref('account.group_account_user').id),
                          (4, self.env.ref('account.group_account_manager').id)],
        })
        # an entry, else the dashboard shows its sample, which has no filter
        self.init_invoice('out_invoice', amounts=[1000.0], taxes=[], invoice_date=fields.Date.today(), post=True)
        march = {'fiscalyear_last_day': 31, 'fiscalyear_last_month': '3'}
        self.env.company.write(march)
        dates = self.env.company.compute_fiscalyear_dates(fields.Date.today())
        checks = [
            {'values': march,
             'expected': [fields.Date.to_string(dates['date_from']), fields.Date.to_string(dates['date_to'])]},
            {'values': {'fiscalyear_last_day': 31, 'fiscalyear_last_month': '12'}, 'expected': 'hidden'},
        ]
        dashboard = self.env.ref('om_spreadsheet_account.dashboard_balance_sheet')
        self.browser_js(
            '/odoo/action-spreadsheet_dashboard.ir_actions_dashboard_action',
            CHECK_FISCAL_YEAR_JS % {'dashboard_id': dashboard.id, 'company_id': self.env.company.id,
                                    'checks': json.dumps(checks)},
            ready="!!(odoo.__WOWL_DEBUG__ && document.querySelector('.o_spreadsheet_dashboard_action'))",
            login='admin',
            timeout=180,
        )
