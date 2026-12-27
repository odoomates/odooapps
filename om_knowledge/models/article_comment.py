import re

from lxml import html as lxml_html

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

# the text kept on each side of the commented text, to find it again when the text changes
CONTEXT_SIZE = 40
# the part of that context used to find a commented text that was edited
FALLBACK_CONTEXT_SIZE = 16
# characters the editor puts around links and code
INVISIBLE_RE = re.compile(r'[\u200b\ufeff]')


def body_text(body):
    """The text of an article body, as the browser reads it: embedded blocks left out."""
    if not body or not str(body).strip():
        return ''
    root = lxml_html.fragment_fromstring(str(body), create_parent='div')
    for embedded in root.xpath('//*[@data-embedded]'):
        tail = embedded.tail
        parent = embedded.getparent()
        parent.remove(embedded)
        if tail:
            previous = embedded.getprevious()
            if previous is not None:
                previous.tail = (previous.tail or '') + tail
            else:
                parent.text = (parent.text or '') + tail
    return INVISIBLE_RE.sub('', root.text_content())


def _common_suffix(a, b):
    size = 0
    while size < min(len(a), len(b)) and a[-1 - size] == b[-1 - size]:
        size += 1
    return size


def _common_prefix(a, b):
    size = 0
    while size < min(len(a), len(b)) and a[size] == b[size]:
        size += 1
    return size


def find_anchor(text, quote, prefix='', suffix=''):
    """Where the commented text is in ``text``, as ``(start, end)``, or ``None``.

    The commented text is searched as it was; among several places, the one whose surroundings match best wins.
    When it was edited, it is found again between the end of the text that was before it and the start of the text
    that was after it.
    """
    if not quote:
        return None
    best = None
    start = text.find(quote)
    while start >= 0:
        score = _common_suffix(text[:start], prefix) + _common_prefix(text[start + len(quote):], suffix)
        if best is None or score > best[0]:
            best = (score, start)
        start = text.find(quote, start + 1)
    if best:
        return best[1], best[1] + len(quote)
    before, after = prefix[-FALLBACK_CONTEXT_SIZE:], suffix[:FALLBACK_CONTEXT_SIZE]
    if len(before) < FALLBACK_CONTEXT_SIZE // 2 and len(after) < FALLBACK_CONTEXT_SIZE // 2:
        return None
    position = text.find(before) if before else 0
    while position >= 0:
        start = position + len(before)
        end = text.find(after, start) if after else min(start + len(quote), len(text))
        if end > start and end - start <= 2 * len(quote) + FALLBACK_CONTEXT_SIZE:
            return start, end
        if not before:
            break
        position = text.find(before, position + 1)
    return None


class OmKnowledgeComment(models.Model):
    _name = 'om.knowledge.comment'
    _description = 'Knowledge Comment Thread'
    _order = 'id'

    article_id = fields.Many2one('om.knowledge.article', required=True, index=True, ondelete='cascade')
    quote = fields.Text('Commented Text', required=True)
    prefix = fields.Char('Text Before')
    suffix = fields.Char('Text After')
    message_ids = fields.One2many('om.knowledge.comment.message', 'comment_id')
    is_resolved = fields.Boolean('Resolved', index=True)
    resolved_uid = fields.Many2one('res.users', 'Resolved by', readonly=True)
    resolved_date = fields.Datetime('Resolved on', readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not (vals.get('quote') or '').strip():
                raise UserError(self.env._('Select the text to comment on.'))
        return super().create(vals_list)

    def write(self, vals):
        if set(vals) - {'is_resolved', 'resolved_uid', 'resolved_date'}:
            raise AccessError(self.env._('A comment keeps the text it is about.'))
        return super().write(vals)

    def _get_anchor(self, text):
        self.ensure_one()
        return find_anchor(text, self.quote, self.prefix or '', self.suffix or '')

    def reply(self, body):
        self.ensure_one()
        body = (body or '').strip()
        if not body:
            raise UserError(self.env._('Write a message first.'))
        self.env['om.knowledge.comment.message'].create({'comment_id': self.id, 'body': body})
        if self.is_resolved:
            self.action_reopen()
        return self.article_id.get_comments()

    def action_resolve(self):
        self.write({'is_resolved': True, 'resolved_uid': self.env.uid, 'resolved_date': fields.Datetime.now()})
        return self.article_id.get_comments()

    def action_reopen(self):
        self.write({'is_resolved': False, 'resolved_uid': False, 'resolved_date': False})
        return self.article_id.get_comments()


class OmKnowledgeCommentMessage(models.Model):
    _name = 'om.knowledge.comment.message'
    _description = 'Knowledge Comment Message'
    _order = 'id'

    comment_id = fields.Many2one('om.knowledge.comment', required=True, index=True, ondelete='cascade')
    article_id = fields.Many2one(related='comment_id.article_id', store=True, index=True)
    body = fields.Text(required=True)
    author_id = fields.Many2one('res.users', default=lambda self: self.env.user, readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals['author_id'] = self.env.uid
        return super().create(vals_list)

    def write(self, vals):
        if set(vals) - {'body'}:
            raise AccessError(self.env._('Only the text of a message can change.'))
        return super().write(vals)
