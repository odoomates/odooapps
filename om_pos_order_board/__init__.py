from . import controllers
from . import models


def post_init_hook(env):
    """ The orders that are in the kitchen now. """
    env['om.pos.kitchen.ticket'].search([('is_open', '=', True)]).order_id._om_board_sync()
