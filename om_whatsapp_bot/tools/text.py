""" What a customer writes, as the bot reads it. """
import re
import unicodedata
from datetime import date


def normalise(text):
    """ Lower case, without accents, the frame of an emoji digit nor
    punctuation around, single spaces. """
    text = unicodedata.normalize('NFKD', (text or '').casefold())
    text = ''.join(char for char in text if not unicodedata.combining(char) and char not in '️⃣')
    return re.sub(r'\s+', ' ', text).strip(' .!?,;:¡¿،؟。！"\'*_~()[]')


def split_words(text):
    """ The words or phrases of a field: one a line, or between commas. """
    return [word for word in (normalise(part) for part in re.split(r'[\n,;]', text or '')) if word]


def is_whole(text, words):
    """ Whether the whole message is one of ``words``. """
    return normalise(text) in words


def mentions(text, words):
    """ Whether one of ``words`` is in the message, as a word of its own. """
    text = normalise(text)
    return any(re.search(rf'(?<!\w){re.escape(word)}(?!\w)', text) for word in words)


def parse_number(text, thousands_sep=','):
    """ The number of ``text`` (1200, 1,200.50, 1.200,50), or None. """
    text = re.sub(r'[\s  \']', '', text or '')
    if not re.fullmatch(r'[+-]?\d[\d.,]*', text):
        return None
    last = max(text.rfind('.'), text.rfind(','))
    if last >= 0:
        separator, other = text[last], ',' if text[last] == '.' else '.'
        decimals = len(text) - last - 1
        thousands = text.count(separator) > 1 or (
            other not in text and decimals == 3 and separator == thousands_sep)
        if thousands:
            if other in text:
                return None
            text = text.replace(separator, '')
        else:
            text = text.replace(other, '').replace(separator, '.')
    try:
        return float(text)
    except ValueError:
        return None


def parse_date(text, date_format='%d/%m/%Y', today=None):
    """ The date of ``text``, or None: 2026-12-31, or the day and the month
    in the order of ``date_format``; without a year, the next one. """
    numbers = re.findall(r'\d+', text or '')
    if not re.fullmatch(r'[\d\s./-]+', (text or '').strip()) or len(numbers) not in (2, 3):
        return None
    today = today or date.today()
    if len(numbers) == 3 and len(numbers[0]) == 4:
        year, month, day = map(int, numbers)
    else:
        first, second = int(numbers[0]), int(numbers[1])
        month_first = 0 <= date_format.find('%m') < date_format.find('%d')
        month, day = (first, second) if month_first else (second, first)
        year = int(numbers[2]) if len(numbers) == 3 else today.year
        if year < 100:
            year += 2000
    try:
        found = date(year, month, day)
        if len(numbers) == 2 and found < today:
            found = date(year + 1, month, day)
    except ValueError:
        return None
    return found
