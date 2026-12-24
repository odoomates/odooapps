from odoo import fields, models


class OmPosOrderBoardMedia(models.Model):
    _name = 'om.pos.order.board.media'
    _inherit = ['om.screen.media.item']
    _description = "Order Board Media"

    board_id = fields.Many2one('om.pos.order.board', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='board_id.company_id', store=True, index=True)
