from odoo import models


class OmWhatsappComposer(models.TransientModel):
    _inherit = 'om.whatsapp.composer'

    def _post_messages(self, records):
        """ A marketing template skips who opted out, also when the user asked
        to send to them: that choice is for the messages about a document. """
        if self.template_id.meta_category == 'MARKETING' and not self.use_exclusion_list:
            self.use_exclusion_list = True
        return super()._post_messages(records)
