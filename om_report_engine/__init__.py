from . import controllers
from . import models


def post_init_hook(env):
    params = env['ir.config_parameter'].sudo()
    key = 'om_report_engine.compact_accounting_pdf'
    if not params.search_count([('key', '=', key)]):
        params.set_bool(key, True)
