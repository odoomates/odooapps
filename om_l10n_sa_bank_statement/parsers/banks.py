"""The Saudi banks whose statement files are recognised, and the names of the columns of their tables.

A bank is recognised from its IBAN (the two digits after the check digits are the code of the bank), its SWIFT
code or its name, in English or in Arabic, in the rows above the table of its statement or in the name of the
file. The columns are found by their names, in English or in Arabic, the same way for every bank: the banks only
add their own names to the common ones.

``source`` tells where the layout comes from:

* ``sample``: checked against a layout published by the bank or a public sample of its statement;
* ``common``: the layout as the customers of the bank commonly describe it, not checked against a sample nor a
  specification of the bank. No Excel or CSV layout below is confirmed by a public sample yet (Arab National
  Bank publishes its MT940 statement, which the Bank Statement Import reads by itself). The IBAN bank codes are
  the codes commonly listed for these banks, not taken from a list published by the Saudi Central Bank.

``shared``: the bank also works in another country (the United Arab Emirates...). Its name alone does not make a
file Saudi: the file must also show a Saudi IBAN, a Saudi SWIFT code or the Saudi riyal.
"""
import re

# code: (name, IBAN bank codes, SWIFT prefix, words of the bank in the rows above the table or the file name,
#        shared with another country, source)
BANKS = {
    'alrajhi': ('Al Rajhi Bank', ('80',), 'RJHI', (
        'al rajhi bank', 'al rajhi', 'alrajhi', 'rajhi bank', 'مصرف الراجحي', 'الراجحي'), False, 'common'),
    'snb': ('Saudi National Bank', ('10', '40'), 'NCBK', (
        'saudi national bank', 'snb', 'alahli', 'national commercial bank', 'samba', 'البنك الأهلي السعودي',
        'الأهلي السعودي', 'البنك الأهلي التجاري'), False, 'common'),
    'riyad': ('Riyad Bank', ('20',), 'RIBL', ('riyad bank', 'riyadbank', 'بنك الرياض'), False, 'common'),
    'sab': ('Saudi Awwal Bank', ('45', '50'), 'SABB', (
        'saudi awwal bank', 'saudi british bank', 'sabb', 'sab', 'alawwal', 'البنك السعودي الأول',
        'البنك السعودي البريطاني', 'ساب'), True, 'common'),
    'alinma': ('Alinma Bank', ('05',), 'INMA', ('alinma bank', 'alinma', 'مصرف الإنماء', 'الإنماء'), False, 'common'),
    'bsf': ('Banque Saudi Fransi', ('55',), 'BSFR', (
        'banque saudi fransi', 'saudi fransi', 'bsf', 'البنك السعودي الفرنسي'), False, 'common'),
    'anb': ('Arab National Bank', ('30',), 'ARNB', (
        'arab national bank', 'anb', 'البنك العربي الوطني'), False, 'common'),
    'albilad': ('Bank Albilad', ('15',), 'ALBI', ('bank albilad', 'albilad', 'بنك البلاد'), False, 'common'),
    'aljazira': ('Bank AlJazira', ('60',), 'BJAZ', ('bank aljazira', 'aljazira', 'بنك الجزيرة'), False, 'common'),
    'saib': ('Saudi Investment Bank', ('65',), 'SIBC', (
        'saudi investment bank', 'saib', 'البنك السعودي للاستثمار'), False, 'common'),
    'gib': ('Gulf International Bank', ('90',), 'GULF', (
        'gulf international bank', 'بنك الخليج الدولي'), True, 'common'),
    'enbd': ('Emirates NBD', ('95',), 'EBIL', (
        'emirates nbd', 'emiratesnbd', 'enbd', 'بنك الإمارات دبي الوطني'), True, 'common'),
    'fab': ('First Abu Dhabi Bank', (), 'NBAD', (
        'first abu dhabi bank', 'bank fab', 'بنك أبوظبي الأول'), True, 'common'),
}
BANK_OF_CODE = {code: bank for bank, values in BANKS.items() for code in values[1]}

# the role of a column, by its name: the names used by the Saudi banks, in English and in Arabic, compared once
# written by ``key()`` (lower case, without spaces nor punctuation nor the Arabic article)
COLUMNS = {
    'date': (
        'Transaction Date', 'Txn Date', 'Tran Date', 'Date', 'Posting Date', 'Post Date', 'Booking Date', 'Trx Date',
        'Trans Date', 'Entry Date', 'Operation Date',
        'التاريخ', 'تاريخ العملية', 'تاريخ الحركة', 'تاريخ القيد', 'تاريخ المعاملة', 'تاريخ العملية الميلادي',
    ),
    'gregorian': (
        'Gregorian Date', 'Date Gregorian', 'Date (Gregorian)', 'Gregorian', 'Date (G)',
        'التاريخ الميلادي', 'تاريخ ميلادي', 'ميلادي', 'التاريخ (ميلادي)',
    ),
    'hijri': (
        'Hijri Date', 'Date Hijri', 'Date (Hijri)', 'Hijri', 'Date (H)',
        'التاريخ الهجري', 'تاريخ هجري', 'هجري', 'التاريخ (هجري)',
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
        'مدين', 'المدين', 'سحب', 'السحب', 'مسحوبات', 'المسحوبات', 'خصم', 'الخصم', 'المبلغ المدين',
    ),
    'credit': (
        'Credit', 'Credits', 'Credit Amount', 'Deposit', 'Deposits', 'Deposit Amount', 'Cr', 'Money In',
        'Paid In', 'Credit Amt',
        'دائن', 'الدائن', 'إيداع', 'الإيداع', 'إيداعات', 'الإيداعات', 'إضافة', 'الإضافة', 'المبلغ الدائن',
    ),
    'amount': ('Amount', 'Transaction Amount', 'Txn Amount', 'Tran Amount', 'المبلغ', 'مبلغ العملية', 'قيمة العملية'),
    'side': (
        'Dr/Cr', 'Cr/Dr', 'Debit/Credit', 'Credit/Debit', 'Dr Cr Indicator', 'Type',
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

ARABIC_DIGITS = {ord(digit): str(number) for number, digit in enumerate('٠١٢٣٤٥٦٧٨٩')}
ARABIC_DIGITS.update({ord(digit): str(number) for number, digit in enumerate('۰۱۲۳۴۵۶۷۸۹')})
# the Arabic decimal and thousands separators
ARABIC_DIGITS.update({ord('٫'): '.', ord('٬'): ',', ord('،'): ','})
LETTERS = str.maketrans({
    'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ة': 'ه', 'ى': 'ي', 'ؤ': 'و', 'ئ': 'ي', 'ـ': None,
})
DIACRITICS = re.compile('[ً-ٰٟ]')


def normalise(text):
    """ the text with Western digits and the Arabic letters written one way only (alef, ta marbuta, ya), without
    the short vowels nor the tatweel: the same word is then always written the same way """
    text = (text or '').translate(ARABIC_DIGITS)
    return DIACRITICS.sub('', text).translate(LETTERS)


def words(text):
    """ the words of a text in lower case, normalised, without the Arabic article ``ال`` """
    result = []
    for word in ''.join(char if char.isalnum() else ' ' for char in normalise(text).lower()).split():
        if word.startswith('ال') and len(word) > 3:
            word = word[2:]
        result.append(word)
    return ' '.join(result)


def key(text):
    """ a name of a column, or a text, as compared: its words without spaces """
    return words(text).replace(' ', '')


ROLE_OF_COLUMN = {key(name): role for role, names in COLUMNS.items() for name in names}


def detect_bank(text, iban=None):
    """ :return: (the code of the bank of a statement, how it was found: 'iban', 'swift' or 'name'), from its
    IBAN, then from the text of the rows above its table and the name of its file (a Saudi SWIFT code first,
    then the name of the bank written first), or (None, None) """
    if iban and len(iban) >= 6 and iban[:2] == 'SA' and iban[4:6] in BANK_OF_CODE:
        return BANK_OF_CODE[iban[4:6]], 'iban'
    upper = ''.join(char if char.isalnum() else ' ' for char in normalise(text).upper()).split()
    for code, values in BANKS.items():
        swift = values[2]
        if any(len(word) in (8, 11) and word.startswith(swift + 'SA') for word in upper):
            return code, 'swift'
    text_words = ' %s ' % words(text)
    found = []
    for code, values in BANKS.items():
        positions = [text_words.find(' %s ' % words(word)) for word in values[3]
                     if ' %s ' % words(word) in text_words]
        if positions:
            found.append((min(positions), code))
    return (min(found)[1], 'name') if found else (None, None)
