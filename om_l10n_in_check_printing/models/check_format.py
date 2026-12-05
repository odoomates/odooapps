from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools.misc import format_date

from .indian_numbers import amount_to_words, group_indian

# CTS-2010: a cheque of 8 x 3 2/3 inches, the bottom 5/8 inch kept clear for the MICR code line
CTS_WIDTH = 203.2
CTS_HEIGHT = 93.2
CTS_MICR_BAND = 15.9
# a cheque is paid within 3 months of its date
VALIDITY_MONTHS = 3
CROSSINGS = [
    ('none', 'No Crossing'),
    ('ac_payee', 'A/c Payee'),
    ('not_negotiable', 'Not Negotiable'),
    ('ac_payee_nn', 'A/c Payee, Not Negotiable'),
]
# the words printed between the two crossing lines, in English as on the cheques
CROSSING_TEXTS = {
    'none': [],
    'ac_payee': ['A/C PAYEE'],
    'not_negotiable': ['NOT NEGOTIABLE'],
    'ac_payee_nn': ['A/C PAYEE', 'NOT NEGOTIABLE'],
}
BANKS = [
    ('sbi', 'State Bank of India'),
    ('hdfc', 'HDFC Bank'),
    ('icici', 'ICICI Bank'),
    ('axis', 'Axis Bank'),
    ('kotak', 'Kotak Mahindra Bank'),
    ('federal', 'Federal Bank'),
    ('canara', 'Canara Bank'),
    ('bob', 'Bank of Baroda'),
    ('pnb', 'Punjab National Bank'),
    ('union', 'Union Bank of India'),
]


class AccountCheckFormat(models.Model):
    _inherit = 'account.check.format'

    om_in_cts = fields.Boolean(
        string='CTS-2010 Cheque',
        help="An Indian cheque of the CTS-2010 standard (8 x 3.67 inches, from the top of the page): nothing may be "
             "printed in the MICR band, the bottom 5/8 inch of the cheque.")
    om_in_bank = fields.Selection(BANKS, string='Bank')
    om_in_ifsc_prefix = fields.Char(
        string='IFSC Prefix', size=4,
        help="The bank code of the IFSC, its first four letters, e.g. SBIN: a bank journal without a cheque format "
             "takes the format of the bank whose code starts the IFSC (Clearing Number) of its bank account.")
    om_in_indian_numbers = fields.Boolean(
        string='Indian Numbering (Lakh, Crore)',
        help="Amounts in rupees are written in words in thousands, lakhs and crores (Rupees One Lakh Twenty Thousand "
             "Only) and in figures with the Indian grouping (1,20,000.00).")
    om_in_words_rupees = fields.Boolean(
        string='Words Start with Rupees', default=True,
        help="Turn it off when the cheque already prints Rupees at the start of the line.")
    om_in_crossing = fields.Selection(
        CROSSINGS, string='Default Crossing', default='ac_payee', required=True,
        help="Printed by the Crossing field, unless the payment has its own crossing.")
    om_in_strike_bearer = fields.Boolean(
        string='Strike "or Bearer" by Default', default=True,
        help="Prints a line over the words OR BEARER of the cheque (an order cheque), unless the payment says "
             "otherwise. Printed by the Strike \"or Bearer\" field.")
    om_in_validity_note = fields.Boolean(
        string='Validity on the Stub',
        help="Prints on the stub until which date the cheque can be presented: 3 months from its date.")

    @api.constrains('om_in_cts', 'print_micr', 'line_ids')
    def _check_om_in_micr_band(self):
        for check_format in self.filtered('om_in_cts'):
            if check_format.print_micr:
                raise ValidationError(_(
                    'The MICR line of a CTS-2010 cheque is printed by the bank: turn off Print the MICR Line on %s.',
                    check_format.name))
            band_top = CTS_HEIGHT - CTS_MICR_BAND
            for line in check_format.line_ids:
                bottom = line.y + max(line.height, line.line_height)
                if line.y < CTS_HEIGHT and bottom > band_top:
                    raise ValidationError(_(
                        'The field %(field)s of the cheque format %(format)s reaches the MICR band of the cheque: '
                        'keep it above %(top).1f mm from the top of the cheque.',
                        field=dict(line._fields['field']._description_selection(self.env)).get(line.field),
                        format=check_format.name, top=band_top))

    # -------------------------------------------------------------------------
    # Printed values
    # -------------------------------------------------------------------------

    def _om_in_applies(self, currency):
        self.ensure_one()
        return self.om_in_indian_numbers and currency.name == 'INR'

    def _format_amount(self, amount, currency):
        if not self._om_in_applies(currency):
            return super()._format_amount(amount, currency)
        text = group_indian(amount, currency.decimal_places)
        if self.amount_with_currency:
            text = '%s%s' % (currency.symbol, text)
        return '**%s**' % text if self.amount_stars else text

    def _format_words(self, amount, currency, lang=None):
        if not self._om_in_applies(currency) or (lang and lang == self.words_lang_2):
            return super()._format_words(amount, currency, lang=lang)
        words = amount_to_words(currency.round(amount), rupees_word=self.om_in_words_rupees)
        if self.words_suffix:
            words = '%s %s' % (words, self.words_suffix)
        if self.words_uppercase:
            words = words.upper()
        return words

    def _om_in_crossing_text(self, crossing):
        """ :return: the crossing words, one per line """
        texts = CROSSING_TEXTS.get(crossing or 'none') or []
        return Markup('<br/>').join(texts) if texts else ''

    def _om_in_valid_until(self, date):
        return date and date + relativedelta(months=VALIDITY_MONTHS, days=-1)

    def _om_in_validity_text(self, date):
        self.ensure_one()
        if not (self.om_in_validity_note and date):
            return ''
        return _('Valid for %(months)s months from its date: present it by %(date)s.',
                 months=VALIDITY_MONTHS, date=format_date(self.env, self._om_in_valid_until(date)))

    def _get_field_values(self, partner_name, amount, currency, date, memo, check_number, company, void=False,
                          bank_account=None):
        values = super()._get_field_values(
            partner_name, amount, currency, date, memo, check_number, company, void=void, bank_account=bank_account)
        values.update({
            'om_crossing': '' if void else self._om_in_crossing_text(self.om_in_crossing),
            'om_bearer': not void and self.om_in_strike_bearer,
        })
        return values

    def _get_sample_pages(self):
        pages = super()._get_sample_pages()
        for page in pages:
            page['om_validity'] = self._om_in_validity_text(fields.Date.context_today(self))
        return pages


class AccountCheckFormatLine(models.Model):
    _inherit = 'account.check.format.line'

    field = fields.Selection(
        selection_add=[('om_crossing', 'Crossing (per Payment)'), ('om_bearer', 'Strike "or Bearer"')],
        ondelete={'om_crossing': 'cascade', 'om_bearer': 'cascade'})
    om_box_pitch = fields.Float(
        string='Box Width (mm)', digits=(16, 2),
        help="Prints each character centred in its own box of this width, e.g. the eight date boxes DDMMYYYY of "
             "a CTS-2010 cheque.")
    om_text_indent = fields.Float(
        string='First Line Indent (mm)', digits=(16, 1),
        help="Starts the first line further right, e.g. the amount in words after the word Rupees printed on "
             "the cheque, the second line starting at the left of the box.")

    @api.constrains('x', 'y', 'height', 'line_height')
    def _check_om_in_micr_band(self):
        self.format_id._check_om_in_micr_band()

    def _get_style(self):
        style = super()._get_style()
        if self.om_text_indent:
            style += '; text-indent: %.2fmm' % self.om_text_indent
        return style

    def _om_is_printed(self, values):
        """ :return: whether the field is printed: a crossing or a strike only when the payment asks for it """
        self.ensure_one()
        if self.field in ('om_crossing', 'om_bearer'):
            return bool(values.get(self.field))
        return True

    def _get_text(self, values):
        if self.field == 'om_crossing':
            return values.get('om_crossing') or ''
        if self.field == 'om_bearer':
            # a line through the middle of the words OR BEARER
            return Markup('<span style="display: inline-block; width: 100%; border-top: 1.5px solid #000; '
                          'vertical-align: middle;"></span>')
        text = super()._get_text(values)
        if self.om_box_pitch and text and not isinstance(text, Markup):
            # each box placed on its own: widths rounded to whole pixels by the PDF engine do not add up
            boxes = Markup('').join(
                Markup('<span style="position: absolute; top: 0; left: %.2fmm; width: %.2fmm; text-align: center;">'
                       '%s</span>') % (index * self.om_box_pitch, self.om_box_pitch, char)
                for index, char in enumerate(text))
            return Markup('<span style="display: inline-block; position: relative; vertical-align: top; '
                          'width: %.2fmm; height: %.2fmm;">%s</span>') % (
                len(text) * self.om_box_pitch, self.line_height, boxes)
        return text
