from . import models


def _post_init_hook(env):
    env['account.chart.template']._om_ae_set_tax_category_codes()
    # VAT registered UAE partners without an e-invoice format get PINT AE, as new ones do.
    partners = env['res.partner'].with_context(active_test=False).search([
        ('ubl_cii_format', '=', False),
        ('vat', '!=', False),
    ])
    partners.filtered(lambda partner: partner._om_ae_suggested_format()).ubl_cii_format = 'pint_ae'
