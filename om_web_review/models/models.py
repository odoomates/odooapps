from lxml import etree
from lxml.builder import E

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools.safe_eval import datetime, safe_eval, time

# keys of the review view itself, not given to the buttons of a view
REVIEW_KEYS = frozenset({'j', 'k', 'e', 'z', '?'})
# records reviewed in one go at most, the rest come with the next search
REVIEW_LIMIT = 2000
PREVIEW_MIMETYPES = ('application/pdf', 'image/')


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    def _get_default_review_view(self):
        """ Review view of a model without one: its name, no button. """
        return E.review()

    # -------------------------------------------------------------------------
    # Pile
    # -------------------------------------------------------------------------

    @api.model
    def _review_done_domain_eval(self, done_domain):
        """ Domain of the records already reviewed, from the done_domain attribute of a review view. """
        if not done_domain:
            return Domain.FALSE
        context = {
            'uid': self.env.uid,
            'user': self.env.user.with_env(self.env(context={})),
            'company_id': self.env.company.id,
            'company_ids': self.env.companies.ids,
            'time': time,
            'datetime': datetime,
            'context_today': lambda: fields.Date.context_today(self),
        }
        return Domain(safe_eval(done_domain, context))

    @api.model
    def _review_done_domain(self, view_id=False):
        arch = etree.fromstring(self.get_view(view_id or None, 'review')['arch'])
        return self._review_done_domain_eval(arch.get('done_domain'))

    @api.model
    def web_review_pile(self, domain=None, order=None, view_id=False, res_ids=None):
        """ Records to review: those of the search not done yet, as the user may read them.

        :param list domain: domain of the search of the view
        :param str order: order of the search, the default order of the model when not given
        :param int view_id: review view, its done_domain tells the records already reviewed
        :param list res_ids: only these records, in this order: those still to review are returned
        :return: ids of the records to review, at most ``REVIEW_LIMIT``
        """
        pending = Domain(domain or []) & ~self._review_done_domain(view_id)
        if res_ids is None:
            return self.search(pending, order=order or None, limit=REVIEW_LIMIT).ids
        ids = [int(res_id) for res_id in res_ids]
        found = set(self.search(pending & Domain('id', 'in', ids)).ids)
        return [res_id for res_id in ids if res_id in found]

    # -------------------------------------------------------------------------
    # Attachment
    # -------------------------------------------------------------------------

    def web_review_attachment(self):
        """ The document to check the record against: its main attachment when it is a PDF or an image, else
        its newest PDF or image.

        :return: dict with ``id``, ``name`` and ``mimetype``, or False
        """
        self.ensure_one()
        self.check_access('read')
        Attachment = self.env['ir.attachment']
        attachment = Attachment
        field = self._fields.get('message_main_attachment_id')
        if field and self._has_field_access(field, 'read'):
            attachment = self.message_main_attachment_id
            if attachment and not self._review_previewable(attachment):
                attachment = Attachment
        if not attachment:
            attachment = Attachment.search([
                ('res_model', '=', self._name),
                ('res_id', '=', self.id),
                '|', ('mimetype', '=', PREVIEW_MIMETYPES[0]), ('mimetype', '=like', f'{PREVIEW_MIMETYPES[1]}%'),
            ], order='id desc', limit=1)
        if not attachment:
            return False
        return {'id': attachment.id, 'name': attachment.name, 'mimetype': attachment.mimetype}

    @api.model
    def _review_previewable(self, attachment):
        mimetype = attachment.mimetype or ''
        return mimetype == PREVIEW_MIMETYPES[0] or mimetype.startswith(PREVIEW_MIMETYPES[1])
