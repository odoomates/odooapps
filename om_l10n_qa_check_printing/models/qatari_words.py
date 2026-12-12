"""The amount of a cheque in Qatari riyals and dirhams written in words, in Arabic and in English.

Arabic: the number agrees with the counted noun as written on Qatari cheques: one and two by the noun itself (ريال
قطري واحد, ريالان قطريان), 3 to 10 with the plural (ثلاثة ريالات قطرية), 11 to 99 with the accusative singular
(أحد عشر ريالاً قطرياً) and the hundreds and round numbers with the genitive singular (مائة ريال قطري, مائتا ريال
قطري), the same for thousands, millions and billions; the whole amount between فقط and لا غير.
"""
from num2words import num2words

ONES = ['', 'واحد', 'اثنان', 'ثلاثة', 'أربعة', 'خمسة', 'ستة', 'سبعة', 'ثمانية', 'تسعة', 'عشرة']
TEENS = {11: 'أحد عشر', 12: 'اثنا عشر'}
TENS = ['', '', 'عشرون', 'ثلاثون', 'أربعون', 'خمسون', 'ستون', 'سبعون', 'ثمانون', 'تسعون']
HUNDREDS = ['', 'مائة', 'مائتان', 'ثلاثمائة', 'أربعمائة', 'خمسمائة', 'ستمائة', 'سبعمائة', 'ثمانمائة', 'تسعمائة']
AND = 'و'

# the forms of a counted noun: one, two, two in construct (before another noun), 3 to 10, 11 to 99, round numbers
THOUSAND = {'one': 'ألف', 'two': 'ألفان', 'two_c': 'ألفا', 'few': 'آلاف', 'acc': 'ألفاً', 'gen': 'ألف'}
MILLION = {'one': 'مليون', 'two': 'مليونان', 'two_c': 'مليونا', 'few': 'ملايين', 'acc': 'مليوناً', 'gen': 'مليون'}
BILLION = {'one': 'مليار', 'two': 'ملياران', 'two_c': 'مليارا', 'few': 'مليارات', 'acc': 'ملياراً', 'gen': 'مليار'}
RIYAL = {'one': 'ريال قطري واحد', 'two': 'ريالان قطريان', 'few': 'ريالات قطرية', 'acc': 'ريالاً قطرياً',
         'gen': 'ريال قطري'}
DIRHAM = {'one': 'درهم واحد', 'two': 'درهمان', 'few': 'دراهم', 'acc': 'درهماً', 'gen': 'درهم'}
ONLY = 'فقط'
NOTHING_ELSE = 'لا غير'
ZERO = 'صفر'


def _join(parts):
    return (' ' + AND).join(part for part in parts if part)


def arabic_below_thousand(number):
    """0 < ``number`` < 1000 in words, as counting a masculine noun (ريال, درهم, ألف)."""
    hundreds, rest = divmod(number, 100)
    if rest <= 10:
        below = ONES[rest]
    elif rest in TEENS:
        below = TEENS[rest]
    elif rest < 20:
        below = '%s عشر' % ONES[rest - 10]
    else:
        tens, ones = divmod(rest, 10)
        below = _join([ONES[ones], TENS[tens]])
    return _join([HUNDREDS[hundreds], below])


def _form(number):
    """The form of the noun counted by ``number`` (> 2): by its last two digits."""
    last = number % 100
    if 3 <= last <= 10:
        return 'few'
    if 11 <= last <= 99:
        return 'acc'
    return 'gen'


def _counted(number, noun, construct=False):
    """``number`` (> 0) followed by ``noun``; ``construct``: another noun follows (ألفا ريال, ألف ريال)."""
    if number == 1:
        return noun['one']
    if number == 2:
        return noun['two_c'] if construct and 'two_c' in noun else noun['two']
    form = _form(number)
    if construct and form == 'acc':
        form = 'gen'
    words = arabic_below_thousand(number)
    if form == 'gen' and words.endswith(HUNDREDS[2]):
        # مائتان before a noun: مائتا
        words = words[:-1]
    return '%s %s' % (words, noun[form])


def arabic_number(number, noun):
    """``number`` (integer, 0 to 999,999,999,999) of ``noun`` (RIYAL, DIRHAM) in Arabic words."""
    if number == 0:
        return '%s %s' % (ZERO, noun['gen'])
    if number <= 2:
        return noun['one' if number == 1 else 'two']
    if number >= 10 ** 12:
        raise ValueError("Amount too large to be written in words: %s" % number)
    rest = number
    scaled = []
    for scale, big in ((10 ** 9, BILLION), (10 ** 6, MILLION), (10 ** 3, THOUSAND)):
        count, rest = divmod(rest, scale)
        if count:
            scaled.append((count, big))
    parts = [_counted(count, big, construct=index == len(scaled) - 1 and not rest)
             for index, (count, big) in enumerate(scaled)]
    if rest:
        parts.append(arabic_below_thousand(rest))
    words = _join(parts)
    # the noun after the whole number: by its last two digits, the genitive after a round number
    form = _form(number) if rest else 'gen'
    if form == 'gen' and words.endswith(HUNDREDS[2]):
        words = words[:-1]
    return '%s %s' % (words, noun[form])


def arabic_amount_words(amount, fraction=False):
    """The amount of a cheque in Qatari riyals in Arabic words: فقط ... ريالاً قطرياً و... درهماً لا غير.
    ``fraction``: the dirhams as a fraction (و67/100) rather than in words."""
    riyals, dirhams = _split(amount)
    if fraction:
        words = arabic_number(riyals, RIYAL)
        if dirhams:
            words = '%s %s%02d/100' % (words, AND, dirhams)
    elif riyals and dirhams:
        words = _join([arabic_number(riyals, RIYAL), arabic_number(dirhams, DIRHAM)])
    elif dirhams:
        words = arabic_number(dirhams, DIRHAM)
    else:
        words = arabic_number(riyals, RIYAL)
    return '%s %s %s' % (ONLY, words, NOTHING_ELSE)


def _english(number):
    words = num2words(number, lang='en').replace(',', '')
    return ' '.join(word if word == 'and' else word.capitalize() if '-' not in word
                    else '-'.join(part.capitalize() for part in word.split('-')) for word in words.split())


def english_amount_words(amount, fraction=False):
    """The amount of a cheque in Qatari riyals in English words: Twelve Thousand ... Qatari Riyals and Sixty-Seven
    Dirhams. ``fraction``: the dirhams as a fraction (and 67/100)."""
    riyals, dirhams = _split(amount)
    riyal_words = '%s %s' % (_english(riyals), 'Qatari Riyal' if riyals == 1 else 'Qatari Riyals')
    if not dirhams:
        return riyal_words
    if fraction:
        return '%s and %02d/100' % (riyal_words, dirhams)
    dirham_words = '%s %s' % (_english(dirhams), 'Dirham' if dirhams == 1 else 'Dirhams')
    return '%s and %s' % (riyal_words, dirham_words) if riyals else dirham_words


def _split(amount):
    """(riyals, dirhams) of a positive amount, the dirhams rounded to two decimals."""
    cents = int(round(abs(amount) * 100))
    return divmod(cents, 100)
