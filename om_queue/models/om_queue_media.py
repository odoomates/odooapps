from odoo import fields, models


class OmQueueMedia(models.Model):
    _name = 'om.queue.media'
    _inherit = ['om.screen.media.item']
    _description = "Queue Display Media"

    queue_id = fields.Many2one('om.queue', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='queue_id.company_id', store=True, index=True)
