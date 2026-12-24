"""The text of an article as a person reads it, cut into passages, and the
form of a text the search compares."""
import json
import re
import unicodedata

from lxml import etree
from lxml import html as lxml_html

PASSAGE_CHARS = 1200
# a new heading starts a new passage once the current one has this size
PASSAGE_MIN = 400
MAX_PASSAGES = 400
SKIPPED_TAGS = {'script', 'style', 'template', 'noscript', 'svg', 'button', 'select', 'textarea', 't'}
HEADINGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
BLOCKS = HEADINGS | {
    'address', 'article', 'aside', 'blockquote', 'br', 'dd', 'details', 'div', 'dl', 'dt', 'figcaption', 'figure',
    'footer', 'header', 'hr', 'li', 'main', 'nav', 'ol', 'p', 'pre', 'section', 'summary', 'table', 'tbody', 'td',
    'tfoot', 'th', 'thead', 'tr', 'ul'}
HIDDEN_STYLE = re.compile(r'(display\s*:\s*none|visibility\s*:\s*hidden)', re.IGNORECASE)
SHOWN_AGAIN = re.compile(r'\bd-(sm|md|lg|xl|xxl)-(?!none)\w')
# scripts written without spaces between the words
UNSPACED = re.compile('[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]+')
NOT_WORD = re.compile(r'[\W_]+')


def _is_hidden(element):
    classes = element.get('class') or ''
    return (
        element.get('hidden') is not None
        or HIDDEN_STYLE.search(element.get('style') or '')
        or ('d-none' in classes.split() and not SHOWN_AGAIN.search(classes))
        or any(name.startswith('t-') for name in element.attrib))


def _embedded_text(element):
    """Dates and blocks of code are part of the text. The other embedded
    components (views, files, videos...) are not."""
    kind = element.get('data-embedded')
    if kind not in ('date', 'syntaxHighlighting'):
        return ''
    try:
        props = json.loads(element.get('data-embedded-props') or '{}')
        value = props.get('date' if kind == 'date' else 'value')
    except (ValueError, AttributeError):
        return ''
    return value if isinstance(value, str) else ''


class _Reader:
    """Turns the html of an article into lines, each with the heading above it."""

    def __init__(self):
        self.lines = []
        self.section = ''
        self.words = []
        self.prefix = ''

    def end_line(self, heading=False):
        text = ' '.join(''.join(self.words).split())
        self.words = []
        if not text:
            return
        if heading:
            self.section = text[:200]
        self.lines.append((self.section, self.prefix + text))
        self.prefix = ''

    def read(self, element):
        self.words.append(element.text or '')
        for child in element:
            self._read_child(child)
            self.words.append(child.tail or '')

    def _read_child(self, element):
        # comments and processing instructions have no text of the article
        if not isinstance(element.tag, str) or element.tag in SKIPPED_TAGS or _is_hidden(element):
            return
        if element.get('data-embedded'):
            self._read_embedded(element)
        elif element.tag == 'tr':
            self._read_row(element)
        elif element.tag == 'pre':
            self._read_code(element.text_content())
        elif element.tag in BLOCKS:
            self.end_line()
            if element.tag == 'li':
                self.prefix = self._bullet(element)
            self.read(element)
            self.end_line(heading=element.tag in HEADINGS)
        else:
            self.read(element)

    def _read_embedded(self, element):
        if element.get('data-embedded') == 'toggleBlock':
            # a title and a text the reader folds and unfolds
            for part in element.iterdescendants():
                if isinstance(part.tag, str) and part.get('data-embedded-editable'):
                    self.end_line()
                    self.read(part)
                    self.end_line()
        elif element.get('data-embedded') == 'date':
            self.words.append(' %s ' % _embedded_text(element))
        else:
            self._read_code(_embedded_text(element))

    def _read_code(self, text):
        self.end_line()
        for line in text.splitlines():
            self.words.append(line)
            self.end_line()

    def _read_row(self, row):
        self.end_line()
        cells = []
        for cell in row:
            if not isinstance(cell.tag, str) or _is_hidden(cell):
                continue
            reader = _Reader()
            reader.read(cell)
            reader.end_line()
            cells.append(' '.join(text for _section, text in reader.lines))
        if any(cells):
            self.words.append(' | '.join(cells))
        self.end_line()

    @staticmethod
    def _bullet(item):
        parent = item.getparent()
        if parent is None or parent.tag != 'ol':
            return '- '
        return '%s. ' % (1 + sum(1 for other in item.itersiblings('li', preceding=True)))


def article_lines(body):
    """[(heading above, line)] of the html of an article."""
    if not body or not str(body).strip():
        return []
    try:
        root = lxml_html.fragment_fromstring(str(body), create_parent='div')
    except (etree.LxmlError, ValueError):
        return []
    reader = _Reader()
    reader.read(root)
    reader.end_line()
    return reader.lines


def cut_text(text, size):
    """Pieces of at most ``size`` characters, cut between two words when possible."""
    while len(text) > size:
        cut = text.rfind(' ', size // 2, size)
        cut = cut if cut > 0 else size
        yield text[:cut].rstrip()
        text = text[cut:].lstrip()
    if text:
        yield text


def article_parts(body, size):
    """The whole text of an article in parts of about ``size`` characters."""
    parts, current = [], ''
    for _section, line in article_lines(body):
        for piece in cut_text(line, size):
            if current and len(current) + len(piece) >= size:
                parts.append(current)
                current = ''
            current = '%s\n%s' % (current, piece) if current else piece
    return [*parts, current] if current or not parts else parts


def article_passages(body):
    """[(heading, text)] of an article: at least one, so that an article without
    text is found by its title."""
    passages = []
    section, current = '', ''
    for heading, line in article_lines(body):
        new_section = heading != section and len(current) >= PASSAGE_MIN
        for piece in cut_text(line, PASSAGE_CHARS):
            if current and (new_section or len(current) + len(piece) >= PASSAGE_CHARS):
                passages.append((section, current))
                current = ''
            new_section = False
            if not current:
                section = heading
            current = '%s\n%s' % (current, piece) if current else piece
    if current or not passages:
        passages.append((section, current))
    return passages[:MAX_PASSAGES]


def _pairs(match):
    run = match.group()
    pairs = [run[index:index + 2] for index in range(len(run) - 1)] or [run]
    return ' %s ' % ' '.join(pairs)


def search_form(text):
    """Lower case, without accents, only words; the scripts without spaces are cut into pairs of
    characters, so that a word inside a sentence is found."""
    text = unicodedata.normalize('NFKD', text or '')
    text = ''.join(char for char in text if unicodedata.category(char) != 'Mn')
    text = NOT_WORD.sub(' ', unicodedata.normalize('NFC', text).casefold())
    return ' '.join(UNSPACED.sub(_pairs, text).split())


def search_words(text, limit=12):
    """[(tsquery, weight)] of the words of a question. The short words of any
    language say the least: they weigh less, and only longer ones match the
    start of a word."""
    result = []
    for word in dict.fromkeys(search_form(text).split()):
        if UNSPACED.match(word):
            result.append(('%s:*' % word, 1.0))
        elif len(word) >= 4:
            # the plural finds the singular
            stem = word[:-1] if len(word) > 4 and word.isalpha() else word
            result.append(('%s:*' % stem, min(len(word), 6) / 6))
        elif len(word) > 1 or word.isdigit():
            result.append((word, 0.5 if word.isdigit() else len(word) / 8))
    result.sort(key=lambda item: -item[1])
    return result[:limit]
