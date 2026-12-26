from odoo import fields, models


class OmSocialIdentity(models.Model):
    """ A customer may stop the marketing messages of a business in WhatsApp
    itself, and take them again: Meta tells it. The phone blacklist is
    something else: a number in it gets no message at all from the composer,
    not even the confirmation of an order. """
    _inherit = 'om.social.identity'

    om_whatsapp_optout_date = fields.Datetime(
        'Marketing Stopped On', readonly=True, copy=False,
        help="The customer stopped the marketing messages of your business in WhatsApp: no marketing template goes to "
             "them. The other messages still do.")

    def _om_whatsapp_set_optout(self, stopped):
        for identity in self.sudo():
            if bool(identity.om_whatsapp_optout_date) != stopped:
                identity.om_whatsapp_optout_date = fields.Datetime.now() if stopped else False
