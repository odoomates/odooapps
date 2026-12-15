import re

from odoo import models

# what a template made in Meta has until a field is set in the place of {{1}}
PLACEHOLDER = re.compile(r"""^(['"])\d+\1$""")


class OmWhatsappTemplate(models.Model):
    _inherit = 'om.whatsapp.template'

    def write(self, vals):
        """ A template Meta does not approve any more, or changed in Odoo
        since, stops its broadcasts at once: also the ones that wait for their
        date. """
        result = super().write(vals)
        if 'meta_status' in vals:
            for broadcast in self.env['om.whatsapp.broadcast'].sudo().search([
                ('template_id', 'in', self.filtered(lambda t: t.meta_status != 'APPROVED').ids),
                ('state', 'in', ('scheduled', 'running')),
            ]):
                broadcast._pause(broadcast.template_id._om_broadcast_problem(broadcast.account_id))
        return result

    def _om_whatsapp_preview_values(self, expressions):
        """ The preview of a broadcast shows the values of a real contact. """
        partner = self.env.context.get('om_broadcast_preview_partner')
        if not partner or self.model != 'res.partner':
            return super()._om_whatsapp_preview_values(expressions)
        record = self.env['res.partner'].browse(partner)
        return {expression: self._meta_render_expression(expression, record) or '-' for expression in expressions}

    def _om_broadcast_problem(self, account):
        """ Why this template cannot be broadcast from ``account``; False
        when it can. """
        self.ensure_one()
        if self.meta_status != 'APPROVED':
            status = dict(self._fields['meta_status']._description_selection(self.env)).get(self.meta_status)
            return ' '.join(filter(None, [
                self.env._("The template %(template)s is not approved by Meta any more, or not yet: %(status)s.",
                           template=self.name, status=status),
                self.meta_reason,
            ]))
        if not self._meta_ready(account):
            return self.env._("The template %(template)s is not approved by Meta for %(account)s.",
                              template=self.name, account=account.name)
        if self.model != 'res.partner':
            return self.env._("The template %(template)s is not about contacts.", template=self.name)
        if self.report_id:
            return self.env._("The template %(template)s attaches a report: send it from its documents.",
                              template=self.name)
        if self.meta_category == 'AUTHENTICATION':
            return self.env._("The template %(template)s is for authentication codes.", template=self.name)
        if any(PLACEHOLDER.match(expression) for expression in self._meta_text()[1]):
            return self.env._("The template %(template)s still has {{ '1' }} in its text: set a field in its place.",
                              template=self.name)
        return False

    def _om_broadcast_components(self, partner):
        """ What Meta needs to send this template to ``partner``, and the
        text they read. """
        self.ensure_one()
        values = self._meta_parameters(partner)
        components = []
        if values:
            components.append({'type': 'body', 'parameters': [{'type': 'text', 'text': value} for value in values]})
        if hasattr(self, '_meta_button_components'):
            components += self._meta_button_components(partner)
        text = re.sub(r'\{\{(\d+)\}\}', lambda match: values[int(match.group(1)) - 1], self._meta_text()[0])
        return components, text
