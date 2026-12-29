from odoo import api, models
from odoo.fields import Domain
from odoo.http import request
from odoo.tools import html2plaintext


class OmAppointmentType(models.Model):
    _name = 'om.appointment.type'
    _inherit = ['om.appointment.type', 'website.multi.mixin', 'website.seo.metadata']

    @api.model
    def _get_public_domain(self):
        domain = super()._get_public_domain()
        website = request and getattr(request, 'website', None)
        if website:
            domain &= Domain('website_id', 'in', [False, website.id])
        return domain

    @api.depends('website_id.domain')
    def _compute_share_url(self):
        return super()._compute_share_url()

    def _default_website_meta(self):
        res = super()._default_website_meta()
        text = html2plaintext(self.description or '', include_references=False).strip()
        if text:
            res['default_opengraph']['og:description'] = res['default_twitter']['twitter:description'] = text[:200]
            res['default_meta_description'] = text[:200]
        return res
