from odoo import SUPERUSER_ID, api

SHOW_PDF_REPORTS_PARAM = 'om_dynamic_reports.show_pdf_reports'


def migrate(cr, version):
    """ The databases using the module before "Show Classic PDF Reports" keep their PDF report menus: the
    setting is turned on for them (new installs start with it off). Left alone when it is set already, so run
    again it changes nothing and a choice made in the settings stays. """
    env = api.Environment(cr, SUPERUSER_ID, {})
    params = env['ir.config_parameter'].sudo()
    if not params.search_count([('key', '=', SHOW_PDF_REPORTS_PARAM)]):
        params.set_bool(SHOW_PDF_REPORTS_PARAM, True)
