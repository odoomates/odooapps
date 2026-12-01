from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestCompanyNotice(AccountTestInvoicingCommon):

    WIZARDS = ('account.balance.report', 'account.report.general.ledger', 'account.report.partner.ledger',
               'account.aged.trial.balance', 'account.tax.report.wizard', 'account.cash.flow.report',
               'accounting.report')
    # the reports that stay per company: the taxes are those of the country of a company
    PER_COMPANY = ('account.tax.report.wizard',)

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

    def test_notice_names_the_active_company(self):
        # only on the reports that stay per company; the others cover the companies of the switcher
        for first, second in ((self.company, self.other), (self.other, self.company)):
            for model, notice in self._notice(first, second).items():
                if model in self.PER_COMPANY:
                    self.assertIn(first.name, notice, model)
                else:
                    self.assertFalse(notice, model)

    def test_the_form_opens_with_it(self):
        env = self.env(context=dict(self.env.context, allowed_company_ids=[self.company.id, self.other.id]))
        form = Form(env['account.tax.report.wizard'])
        self.assertIn(self.company.name, form.company_notice)

    def test_every_form_shows_it(self):
        for model in self.WIZARDS:
            self.assertIn('company_notice', self.env[model].get_view(view_type='form')['arch'], model)
