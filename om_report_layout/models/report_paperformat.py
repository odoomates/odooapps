from odoo import models


class ReportPaperformat(models.Model):
    _inherit = 'report.paperformat'

    def _om_unlink_if_unused(self):
        """Remove the paper formats of report layouts that nothing uses any more."""
        paperformats = self.sudo().exists()
        if not paperformats:
            return
        used = self.env['res.company'].sudo().with_context(active_test=False).search(
            [('paperformat_id', 'in', paperformats.ids)]).paperformat_id
        used |= self.env['om.report.layout'].sudo().with_context(active_test=False).search(
            [('paperformat_id', 'in', paperformats.ids)]).paperformat_id
        (paperformats - used).filtered(lambda p: not p.report_ids).unlink()
