from datetime import date

from odoo.tests import TransactionCase, tagged

from odoo.addons.om_l10n_qa_check_printing.models.qatari_words import arabic_amount_words, english_amount_words

ARABIC_12345_67 = 'فقط اثنا عشر ألفاً وثلاثمائة وخمسة وأربعون ريالاً قطرياً وسبعة وستون درهماً لا غير'


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestChequeQatar(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.qar = cls.env.ref('base.QAR')
        cls.qar.active = True
        cls.company = cls.env['res.company'].create({
            'name': 'Doha Cheque Trading', 'country_id': cls.env.ref('base.qa').id, 'currency_id': cls.qar.id})
        cls.env.user.company_ids |= cls.company
        cls.leaf = cls.env.ref('om_l10n_qa_check_printing.check_format_qa_leaf')

    def values(self, amount, currency=None, check_format=None, **kwargs):
        return (check_format or self.leaf)._get_field_values(
            'Al Wakra Supplies', amount, currency or self.qar, date(2026, 12, 7), 'BILL/2026/0001', '000123',
            self.company, **kwargs)

    def test_arabic_words(self):
        """The number agrees with the riyal and the dirham: one and two by the noun, 3 to 10 with the plural, 11 to
        99 with the accusative, round numbers and hundreds with the genitive (مائتا before the noun)."""
        cases = {
            1: 'ريال قطري واحد', 2: 'ريالان قطريان', 3: 'ثلاثة ريالات قطرية', 10: 'عشرة ريالات قطرية',
            11: 'أحد عشر ريالاً قطرياً', 21: 'واحد وعشرون ريالاً قطرياً', 100: 'مائة ريال قطري',
            101: 'مائة وواحد ريال قطري', 103: 'مائة وثلاثة ريالات قطرية', 200: 'مائتا ريال قطري',
            1000: 'ألف ريال قطري', 2000: 'ألفا ريال قطري', 3000: 'ثلاثة آلاف ريال قطري',
            12000: 'اثنا عشر ألف ريال قطري', 200000: 'مائتا ألف ريال قطري',
            250000: 'مائتان وخمسون ألف ريال قطري', 2500000: 'مليونان وخمسمائة ألف ريال قطري',
            0.5: 'خمسون درهماً', 0.05: 'خمسة دراهم', 1.02: 'ريال قطري واحد ودرهمان',
        }
        for amount, words in cases.items():
            with self.subTest(amount=amount):
                self.assertEqual(arabic_amount_words(amount), 'فقط %s لا غير' % words)
        self.assertEqual(arabic_amount_words(12345.67), ARABIC_12345_67)
        self.assertEqual(arabic_amount_words(12345.67, fraction=True),
                         'فقط اثنا عشر ألفاً وثلاثمائة وخمسة وأربعون ريالاً قطرياً و67/100 لا غير')

    def test_english_words(self):
        self.assertEqual(english_amount_words(12345.67),
                         'Twelve Thousand Three Hundred and Forty-Five Qatari Riyals and Sixty-Seven Dirhams')
        self.assertEqual(english_amount_words(1.01), 'One Qatari Riyal and One Dirham')
        self.assertEqual(english_amount_words(0.5), 'Fifty Dirhams')
        self.assertEqual(english_amount_words(2000, fraction=True), 'Two Thousand Qatari Riyals')
        self.assertEqual(english_amount_words(99.999), 'One Hundred Qatari Riyals')

    def test_printed_values(self):
        """A Qatari format prints the English words in the first words field, the Arabic in the second, for riyals
        only; other currencies and the void pages keep the cheque format's own words."""
        values = self.values(12345.67)
        self.assertEqual(values['amount_in_words'],
                         'TWELVE THOUSAND THREE HUNDRED AND FORTY-FIVE QATARI RIYALS AND SIXTY-SEVEN DIRHAMS ONLY')
        self.assertEqual(values['amount_in_words_2'], ARABIC_12345_67)
        self.leaf.write({'words_uppercase': False, 'words_cents': 'fraction'})
        self.assertEqual(self.values(500.25)['amount_in_words'],
                         'Five Hundred Qatari Riyals and 25/100 Only')
        usd = self.values(12345.67, currency=self.env.ref('base.USD'))
        self.assertNotIn('Qatari', usd['amount_in_words'])
        self.assertEqual(usd['amount_in_words_2'], '')
        self.assertEqual(self.values(12345.67, void=True)['amount_in_words_2'], '')
        self.leaf.om_qa_words = False
        self.assertNotIn('Qatari', self.values(12345.67)['amount_in_words'])

    def test_right_to_left_and_preview(self):
        arabic_line = self.leaf.line_ids.filtered('om_qa_rtl')
        self.assertEqual(arabic_line.field, 'amount_in_words_2')
        self.assertIn('direction: rtl', arabic_line._get_style())
        self.assertNotIn('direction: rtl', (self.leaf.line_ids - arabic_line)[0]._get_style())
        preview = str(self.leaf.with_company(self.company)._render_preview())
        self.assertIn(ARABIC_12345_67, preview)
        self.assertIn('direction: rtl', preview)

    def test_default_format_unchanged(self):
        """The Qatari format comes after the Gulf Cheque Leaf: a Qatari bank journal without a format keeps
        printing on the Gulf leaf."""
        self.env['account.chart.template'].try_loading('qa', company=self.company, install_demo=False)
        journal = self.env['account.journal'].search([('company_id', '=', self.company.id), ('type', '=', 'bank')],
                                                     limit=1)
        self.assertEqual(journal._get_check_format(),
                         self.env.ref('om_account_check_printing.check_format_gulf_leaf'))
        journal.check_format_id = self.leaf
        self.assertEqual(journal._get_check_format(), self.leaf)
