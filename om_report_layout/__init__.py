from odoo import SUPERUSER_ID, api

from . import controllers
from . import models
from . import wizard


def uninstall_hook(cr, registry):
    """Companies printing with the designed layout go back to the Odoo layout they had before (the
    standard one if unknown); the paper formats of the layouts are removed when nothing uses them."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    view = env.ref('om_report_layout.external_layout_designed', raise_if_not_found=False)
    if not view:
        return
    standard = env.ref('web.external_layout_standard', raise_if_not_found=False)
    companies = env['res.company'].sudo().with_context(active_test=False).search(
        [('external_report_layout_id', '=', view.id)])
    for company in companies:
        previous = company.om_report_layout_previous_id
        company.external_report_layout_id = previous if previous.exists() else standard
    env['om.report.layout'].sudo().with_context(active_test=False).search([])._om_unlink_paperformats()
