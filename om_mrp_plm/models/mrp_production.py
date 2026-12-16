from odoo import api, fields, models
from odoo.exceptions import UserError


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    om_bom_revision = fields.Integer(related='bom_id.om_revision', string="BoM Revision")
    om_bom_revision_state = fields.Selection(related='bom_id.om_revision_state', string="BoM Revision Status")
    om_current_bom_id = fields.Many2one('mrp.bom', compute='_compute_om_current_bom_id', compute_sudo=True)

    @api.depends('bom_id', 'bom_id.om_revision_state')
    def _compute_om_current_bom_id(self):
        for production in self:
            bom = production.bom_id
            production.om_current_bom_id = bom._om_plm_current() if bom.om_revision_state == 'old' else False

    @api.constrains('bom_id')
    def _check_om_bom_not_proposed(self):
        self.bom_id._om_plm_check_not_proposed()

    def action_om_use_current_revision(self):
        """ On request only: a draft order moves to the revision in use, with its components and operations. """
        for production in self:
            if production.state != 'draft':
                raise UserError(self.env._("%s is not a draft: it keeps its bill of materials.", production.name))
            current = production.om_current_bom_id.sudo(False)
            if not current:
                continue
            if not current.active:
                raise UserError(self.env._("%s is archived.", current.display_name))
            if current.type != 'normal':
                raise UserError(self.env._("%s is not manufactured with an order.", current.display_name))
            previous = production.bom_id
            production._link_bom(current)
            production.message_post(body=self.env._(
                "%(new)s instead of %(old)s.", new=current.display_name, old=previous.display_name))
        return True
