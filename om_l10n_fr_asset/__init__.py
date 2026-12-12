from . import models
from . import wizard
from .models.res_company import FRENCH_CHARTS


def _post_init_hook(env):
    """ The PCG accounts of the derogatory depreciation in the companies on a French chart of accounts. """
    env['res.company'].search([('chart_template', 'in', FRENCH_CHARTS)])._create_derogatory_accounts()
