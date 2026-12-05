from . import models


def _post_init_hook(env):
    env['account.chart.template']._om_ae_set_tax_category_codes()


def _uninstall_hook(env):
    env['res.partner']._clear_removed_edi_formats('pint_ae')
