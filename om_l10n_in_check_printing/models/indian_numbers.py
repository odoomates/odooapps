""" Amounts written the Indian way: words in thousands, lakhs and crores, digits grouped 1,20,000.00 """

ONES = [
    '', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve',
    'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen',
]
TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety']
CRORE = 10 ** 7
LAKH = 10 ** 5


def _below_hundred(number):
    if number < 20:
        return ONES[number]
    return ' '.join(word for word in (TENS[number // 10], ONES[number % 10]) if word)


def _below_thousand(number):
    words = []
    if number >= 100:
        words += [ONES[number // 100], 'Hundred']
    if number % 100:
        words.append(_below_hundred(number % 100))
    return ' '.join(words)


def number_to_words(number):
    """ :return: a whole number in words, e.g. 1234567 is 'Twelve Lakh Thirty Four Thousand Five Hundred Sixty
                 Seven'; above 99 crore the crores are counted in the same way (One Hundred Crore) """
    number = int(number)
    if number < 0:
        return 'Minus %s' % number_to_words(-number)
    if number == 0:
        return 'Zero'
    words = []
    if number >= CRORE:
        words += [number_to_words(number // CRORE), 'Crore']
        number %= CRORE
    for unit, name in ((LAKH, 'Lakh'), (1000, 'Thousand')):
        if number >= unit:
            words += [_below_hundred(number // unit), name]
            number %= unit
    if number:
        words.append(_below_thousand(number))
    return ' '.join(words)


def split_amount(amount, decimals=2):
    """ :return: (rupees, paise) of an amount rounded to the decimals of the currency """
    integral, _sep, fractional = f'{abs(amount):.{decimals}f}'.partition('.')
    return int(integral), int((fractional or '0')[:2].ljust(2, '0'))


def amount_to_words(amount, rupees_word=True):
    """ :return: e.g. 'Rupees One Lakh Twenty Thousand and Fifty Paise' (the suffix 'Only' is added by the format) """
    rupees, paise = split_amount(amount)
    words = number_to_words(rupees)
    if rupees_word:
        words = 'Rupees %s' % words
    if paise:
        words = '%s and %s Paise' % (words, number_to_words(paise))
    return words


def group_indian(amount, decimals=2):
    """ :return: the amount with the Indian digit grouping, e.g. 1,20,000.00 and 1,23,45,678.90 """
    text = f'{abs(amount):.{decimals}f}'
    integral, sep, fractional = text.partition('.')
    head, tail = integral[:-3], integral[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    integral = ','.join(groups + [tail])
    return '%s%s%s%s' % ('-' if amount < 0 and float(text) else '', integral, sep, fractional)
