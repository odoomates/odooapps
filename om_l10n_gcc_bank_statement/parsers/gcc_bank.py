"""The base of the readers of the table statements of the GCC banks (see ``om_account_bank_statement_import``
``parsers/bank_table.py``): the columns, the account and the balance rows written in English or in Arabic, the
Arabic digits, the IBANs and the currencies of the GCC countries.

A country module subclasses ``GccBankReader`` with its ``country`` (the IBAN prefix), its banks
(``detect_bank``, ``BANK_OF_CODE``), the narration of its banks, and registers an instance with
``account.statement.import._om_bank_table_readers()``. This module registers no reader.
"""
import re

from odoo.addons.om_account_bank_statement_import.parsers.bank_table import BankTableReader

from . import gcc_iban

ARABIC_DIGITS = {ord(digit): str(number) for number, digit in enumerate('٠١٢٣٤٥٦٧٨٩')}
ARABIC_DIGITS.update({ord(digit): str(number) for number, digit in enumerate('۰۱۲۳۴۵۶۷۸۹')})
# the Arabic decimal and thousands separators
ARABIC_DIGITS.update({ord('٫'): '.', ord('٬'): ',', ord('،'): ','})
LETTERS = str.maketrans({
    'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ة': 'ه', 'ى': 'ي', 'ؤ': 'و', 'ئ': 'ي', 'ـ': None,
})
DIACRITICS = re.compile('[ً-ٰٟ]')


def normalise(text):
    """The text with Western digits and the Arabic letters written one way only (alef, ta marbuta, ya), without
    the short vowels nor the tatweel: the same word is then always written the same way."""
    text = (text or '').translate(ARABIC_DIGITS)
    return DIACRITICS.sub('', text).translate(LETTERS)


def words(text):
    """The words of a text in lower case, normalised, without the Arabic article."""
    result = []
    for word in ''.join(char if char.isalnum() else ' ' for char in normalise(text).lower()).split():
        if word.startswith('ال') and len(word) > 3:
            word = word[2:]
        result.append(word)
    return ' '.join(result)


def key(text):
    """A name of a column, or a text, as compared: its words without spaces."""
    return words(text).replace(' ', '')


# the names of the columns written by the GCC banks, in English and in Arabic
COLUMNS = {
    'date': (
        'Transaction Date', 'Txn Date', 'Tran Date', 'Date', 'Posting Date', 'Post Date', 'Booking Date', 'Trx Date',
        'Trans Date', 'Entry Date', 'Operation Date',
        'التاريخ', 'تاريخ العملية', 'تاريخ الحركة', 'تاريخ القيد', 'تاريخ المعاملة',
    ),
    'value_date': (
        'Value Date', 'Value Dt', 'Val Date', 'Effective Date',
        'تاريخ القيمة', 'تاريخ الاستحقاق', 'تاريخ التسوية',
    ),
    'label': (
        'Description', 'Narration', 'Narrative', 'Particulars', 'Transaction Details', 'Transaction Description',
        'Details', 'Remarks', 'Transaction Remarks', 'Transaction Narrative', 'Payment Details',
        'الوصف', 'البيان', 'التفاصيل', 'تفاصيل العملية', 'وصف العملية', 'الشرح', 'تفاصيل الحركة', 'وصف الحركة',
        'الملاحظات',
    ),
    'ref': (
        'Cheque No', 'Cheque Number', 'Chq No', 'Ref No', 'Reference', 'Reference No', 'Reference Number',
        'Customer Reference', 'Cheque Reference', 'Chq Ref No', 'Instrument No', 'Bank Reference',
        'رقم الشيك', 'المرجع', 'رقم المرجع', 'الرقم المرجعي', 'مرجع العملية',
    ),
    'debit': (
        'Debit', 'Debits', 'Debit Amount', 'Withdrawal', 'Withdrawals', 'Withdrawal Amount', 'Dr', 'Money Out',
        'Paid Out', 'Debit Amt',
        'مدين', 'سحب', 'مسحوبات', 'خصم', 'المبلغ المدين',
    ),
    'credit': (
        'Credit', 'Credits', 'Credit Amount', 'Deposit', 'Deposits', 'Deposit Amount', 'Cr', 'Money In',
        'Paid In', 'Credit Amt',
        'دائن', 'إيداع', 'إيداعات', 'إضافة', 'المبلغ الدائن',
    ),
    'amount': ('Amount', 'Transaction Amount', 'Txn Amount', 'Tran Amount', 'المبلغ', 'مبلغ العملية', 'قيمة العملية'),
    'side': (
        'Dr/Cr', 'Cr/Dr', 'Debit/Credit', 'Credit/Debit', 'Dr Cr Indicator',
        'مدين/دائن', 'دائن/مدين', 'نوع القيد',
    ),
    'balance': (
        'Balance', 'Running Balance', 'Available Balance', 'Ledger Balance', 'Book Balance', 'Balance Amount',
        'الرصيد', 'رصيد', 'الرصيد المتاح', 'الرصيد بعد العملية', 'الرصيد الجاري',
    ),
    'transaction_id': (
        'Transaction ID', 'Transaction Reference', 'Tran ID', 'Txn ID', 'Transaction No',
        'رقم العملية', 'رقم الحركة', 'معرف العملية',
    ),
    'transaction_type': ('Transaction Type', 'Tran Type', 'Txn Type', 'نوع العملية', 'نوع الحركة'),
}
# the way the GCC currencies are written next to an amount, besides their codes
CURRENCY_MARKS = (r'د\.?\s?إ\.?', r'ر\.?\s?س\.?', r'ر\.?\s?ع\.?', r'د\.?\s?ب\.?', r'ر\.?\s?ق\.?', r'د\.?\s?ك\.?', 'درهم',
                  'ريال', 'دينار', '\u20c1')


class GccBankReader(BankTableReader):
    """The reader of the table statements of the banks of one GCC country: set ``country`` (AE, SA, OM, BH, QA or
    KW), the IBAN and the currency follow."""

    ROLE_OF_COLUMN = {key(name): role for role, names in COLUMNS.items() for name in names}
    common_columns = False
    account_words = re.compile(r'\b(?:a/?c|account|acct)\b|حساب', re.IGNORECASE)
    opening_words = BankTableReader.opening_words + ('رصيدافتتاحي', 'رصيدسابق', 'رصيداول')
    closing_words = BankTableReader.closing_words + ('رصيدختامي', 'رصيدنهايه', 'رصيداقفال')
    currency_marks = CURRENCY_MARKS

    def __init__(self):
        spec = gcc_iban.IBANS.get(self.country)
        if spec:
            self.iban_length, self.iban_bank_length = spec[0], spec[1]
        currency = gcc_iban.CURRENCIES.get(self.country.lower())
        if currency and not self.currencies:
            self.currencies = (currency,)
        suffixes = [key(currency) for currency in self.currencies]
        self.column_suffixes = (*('in' + suffix for suffix in suffixes), *suffixes, 'amount', 'amt')

    def key(self, value):
        return key(self.text(value))

    def text(self, value):
        """The text of a cell with Western digits: the words keep their spelling."""
        return super().text(value).translate(ARABIC_DIGITS)

    def iban_parts(self, iban):
        """{'country', 'bank_code', 'account'} of an IBAN of the country, or None."""
        parts = gcc_iban.iban_parts(iban)
        return parts if parts and parts['country'] == self.country else None
