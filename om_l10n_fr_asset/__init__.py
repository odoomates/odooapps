from . import models
from . import wizard
from .models.res_company import FRENCH_CHARTS


def _post_init_hook(env):
    """ The PCG accounts of the derogatory depreciation in the companies on a French chart of accounts, and the
    empty settings of their assets filled as the French localization proposes (French Financial Statements). """
    companies = env['res.company'].search([('chart_template', 'in', FRENCH_CHARTS)])
    companies._create_derogatory_accounts()
    if hasattr(companies, '_om_prefill_settings'):
        companies._om_prefill_settings()
