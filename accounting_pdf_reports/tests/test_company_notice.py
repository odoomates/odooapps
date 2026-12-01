from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestCompanyNotice(AccountTestInvoicingCommon):

    WIZARDS = ('account.balance.report', 'account.report.general.ledger', 'account.report.partner.ledger',
               'account.aged.trial.balance', 'account.tax.report.wizard', 'account.cash.flow.report',
               'accounting.report')

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.other = cls.company_data_2['company'] if getattr(cls, 'company_data_2', None) \
            else cls.setup_other_company()['company']
        cls.env.user.company_ids |= cls.other

    def _notice(self, *companies):
        env = self.env(context=dict(self.env.context, allowed_company_ids=[company.id for company in companies]))
        # what the form opens with
        return {model: env[model].default_get(['company_notice']).get('company_notice') for model in self.WIZARDS}

    def test_no_notice_with_one_company(self):
        self.assertFalse(any(self._notice(self.company).values()))

    def test_no_notice_with_several_companies(self):
        # the reports cover the companies of the switcher; the tax report lets the user choose (Companies)
        for first, second in ((self.company, self.other), (self.other, self.company)):
            for model, notice in self._notice(first, second).items():
                self.assertFalse(notice, model)

    def test_the_tax_form_opens_with_the_choice(self):
        env = self.env(context=dict(self.env.context, allowed_company_ids=[self.company.id, self.other.id]))
        form = Form(env['account.tax.report.wizard'])
        self.assertEqual(form.tax_companies, 'all')
        self.assertIn(self.company.name, form.tax_companies_notice)
        form.tax_companies = 'active'
        self.assertIn(self.company.name, form.tax_companies_notice)

    def test_every_form_shows_it(self):
        for model in self.WIZARDS:
            self.assertIn('company_notice', self.env[model].get_view(view_type='form')['arch'], model)
