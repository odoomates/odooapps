from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_show_pdf_reports = fields.Boolean(
        string="Show Classic PDF Reports",
        config_parameter='om_dynamic_reports.show_pdf_reports',
        help="Also show the classic PDF report menus under Reporting next to the Dynamic Reports. "
             "The dynamic reports print to PDF too.")
    om_compact_accounting_pdf = fields.Boolean(
        string="Compact Accounting PDF Layout",
        config_parameter='om_report_engine.compact_accounting_pdf',
        help="Use a compact layout for accounting working papers. "
             "Partner statements and custom report layouts keep their existing layout.",
    )
    om_amount_unit = fields.Selection(related='company_id.om_amount_unit', readonly=False)
