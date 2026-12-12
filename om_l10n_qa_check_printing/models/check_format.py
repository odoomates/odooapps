from odoo import api, fields, models

from .qatari_words import arabic_amount_words, english_amount_words


class AccountCheckFormat(models.Model):
    _inherit = 'account.check.format'

    om_qa_words = fields.Boolean(
        string='Qatari Riyals in Arabic and English',
        help="Amounts in Qatari riyals are written in words in English in the Amount in Words field (Twelve "
             "Thousand Qatari Riyals and Fifty Dirhams) and in Arabic in the Amount in Words (Second Language) field "
             "(فقط اثنا عشر ألف ريال قطري وخمسون درهماً لا غير), with the Arabic forms of the riyal and the dirham "
             "after each number, whatever the languages installed.")

    @api.depends('om_qa_words', 'line_ids.om_qa_rtl')
    def _compute_preview_html(self):
        return super()._compute_preview_html()

    def _om_qa_applies(self, currency):
        self.ensure_one()
        return self.om_qa_words and currency.name == 'QAR'

    def _get_field_values(self, partner_name, amount, currency, date, memo, check_number, company, void=False,
                          bank_account=None):
        values = super()._get_field_values(
            partner_name, amount, currency, date, memo, check_number, company, void=void, bank_account=bank_account)
        if void or not self._om_qa_applies(currency):
            return values
        fraction = self.words_cents == 'fraction'
        words = english_amount_words(amount, fraction=fraction)
        if self.words_suffix:
            words = '%s %s' % (words, self.with_context(lang='en_US').words_suffix)
        values['amount_in_words'] = words.upper() if self.words_uppercase else words
        values['amount_in_words_2'] = arabic_amount_words(amount, fraction=fraction)
        return values


class AccountCheckFormatLine(models.Model):
    _inherit = 'account.check.format.line'

    om_qa_rtl = fields.Boolean(
        string='Right to Left (Arabic)',
        help="Writes the field from right to left, as the Arabic amount in words: the text starts at the right edge "
             "of the box and the stars fill it to the left.")

    def _get_style(self):
        style = super()._get_style()
        return '%s; direction: rtl' % style if self.om_qa_rtl else style
