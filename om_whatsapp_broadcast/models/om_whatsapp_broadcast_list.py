from odoo import api, fields, models


class OmWhatsappBroadcastList(models.Model):
    """ Contacts picked by hand, for the broadcasts sent again and again to
    the same people. """
    _name = 'om.whatsapp.broadcast.list'
    _description = 'WhatsApp Recipient List'
    _order = 'name, id'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company,
                                 help="Leave empty to share the list between companies.")
    partner_ids = fields.Many2many(
        'res.partner', 'om_whatsapp_broadcast_list_partner_rel', 'list_id', 'partner_id', string='Contacts')
    partner_count = fields.Integer('Number of Contacts', compute='_compute_partner_count')
    no_optin_count = fields.Integer('Without Opt-in', compute='_compute_partner_count')

    @api.depends('partner_ids.om_whatsapp_optin_date')
    def _compute_partner_count(self):
        for recipients in self:
            recipients.partner_count = len(recipients.partner_ids)
            recipients.no_optin_count = len(recipients.partner_ids.filtered(lambda p: not p.om_whatsapp_optin_date))
