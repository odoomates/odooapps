from . import models
from . import wizard


def _post_init_hook(env):
    """ The settings of the companies on a French chart of accounts: only the empty ones are filled. """
    env['res.company'].search([('chart_template', '!=', False)])._om_prefill_settings()
