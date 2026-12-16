from odoo import api, fields, models


class OmMrpBomCompare(models.TransientModel):
    _name = 'om.mrp.bom.compare'
    _description = "Compare Two Revisions"

    old_bom_id = fields.Many2one(
        'mrp.bom', string="From", required=True, ondelete='cascade', domain="[('id', 'in', possible_bom_ids)]",
        context={'active_test': False})
    new_bom_id = fields.Many2one(
        'mrp.bom', string="To", required=True, ondelete='cascade', domain="[('id', 'in', possible_bom_ids)]",
        context={'active_test': False})
    possible_bom_ids = fields.Many2many('mrp.bom', compute='_compute_possible_bom_ids')
    comparison = fields.Html(compute='_compute_comparison', sanitize=False)

    @api.depends('new_bom_id')
    def _compute_possible_bom_ids(self):
        for wizard in self:
            wizard.possible_bom_ids = wizard.new_bom_id._om_plm_family()

    @api.depends('old_bom_id', 'new_bom_id')
    def _compute_comparison(self):
        for wizard in self:
            old, new = wizard.old_bom_id._origin, wizard.new_bom_id._origin
            (old | new).check_access('read')
            wizard.comparison = old and new and old._om_plm_comparison_html(
                old._om_plm_snapshot(), new._om_plm_snapshot(), old.display_name, new.display_name)
