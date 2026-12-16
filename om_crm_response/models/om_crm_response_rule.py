from odoo import api, fields, models
from odoo.api import ormcache
from odoo.exceptions import ValidationError

from odoo.addons.crm.models.crm_stage import AVAILABLE_PRIORITIES

NOTICES = [('message', 'Message'), ('activity', 'Activity'), ('none', 'Nothing')]
# what changes the due time of the leads that wait
TARGET_FIELDS = {
    'active', 'sequence', 'company_id', 'team_ids', 'tag_ids', 'source_ids', 'priority', 'hand_made', 'first_hours',
    'next_hours', 'pause_stage_ids', 'warn_hours',
}


class OmCrmResponseRule(models.Model):
    """ Within how many working hours the leads it is for get an answer. The
    first one that fits a lead counts, in the order of the list. """
    _name = 'om.crm.response.rule'
    _description = 'Reply-time Target'
    _order = 'sequence, id'
    _clear_cache_name = 'default'

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, index=True)
    team_ids = fields.Many2many(
        'crm.team', 'om_crm_response_rule_team_rel', 'rule_id', 'team_id', string='Sales Teams',
        help="Empty: every team.")
    tag_ids = fields.Many2many(
        'crm.tag', 'om_crm_response_rule_tag_rel', 'rule_id', 'tag_id', string='Tags',
        help="Leads with at least one of these tags. Empty: every lead.")
    source_ids = fields.Many2many(
        'utm.source', 'om_crm_response_rule_source_rel', 'rule_id', 'source_id', string='Sources',
        help="Leads from one of these sources. Empty: every lead.")
    priority = fields.Selection(
        AVAILABLE_PRIORITIES, string='Minimum Priority', required=True, default=AVAILABLE_PRIORITIES[0][0])
    hand_made = fields.Boolean(
        'Leads Entered by Hand', default=True,
        help="Also for the leads a user enters. Unchecked: only for the ones that come in by themselves, from an "
             "email, the website or a chat. Imported leads never have a target.")
    first_hours = fields.Float(
        'First Answer Within', default=4.0, help="Working hours from the creation of the lead. 0: no target.")
    next_hours = fields.Float(
        'Next Answers Within', help="Working hours from a later message of the customer. 0: no target.")
    pause_stage_ids = fields.Many2many(
        'crm.stage', 'om_crm_response_rule_stage_rel', 'rule_id', 'stage_id', string='Paused in Stages',
        help="The clock stops while the lead is in one of these stages.")
    warn_hours = fields.Float(
        'Warn Before', default=1.0, help="Working hours before the limit the salesperson is told. 0: no warning.")
    warn_notice = fields.Selection(NOTICES, string='Salesperson Gets', required=True, default='message')
    late_notice = fields.Selection(NOTICES, string='Team Leader Gets', required=True, default='message')
    response_count = fields.Integer('Answers', compute='_compute_response_count')

    @api.constrains('first_hours', 'next_hours', 'warn_hours')
    def _check_hours(self):
        for rule in self:
            if min(rule.first_hours, rule.next_hours, rule.warn_hours) < 0:
                raise ValidationError(self.env._("The hours of a reply-time target cannot be negative."))

    def _compute_response_count(self):
        counts = dict(self.env['om.crm.response']._read_group(
            [('rule_id', 'in', self.ids)], ['rule_id'], ['__count']))
        for rule in self:
            rule.response_count = counts.get(rule, 0)

    # ------------------------------------------------------------
    # CRUD: the leads that wait follow the targets
    # ------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        rules = super().create(vals_list)
        rules._update_waiting()
        return rules

    def write(self, vals):
        result = super().write(vals)
        if TARGET_FIELDS & set(vals):
            self._update_waiting()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_update_waiting(self):
        self.with_context(om_response_deleted_rules=self.ids)._update_waiting()

    def _update_waiting(self):
        """ The leads nobody answered yet get the due time of the targets as
        they are now. """
        self.env['crm.lead']._om_response_run()
        waiting = self.env['om.crm.response'].sudo().search([('state', '!=', 'answered')])
        waiting.lead_id.with_context(active_test=False)._om_response_sync(fields.Datetime.now())

    @api.model
    @ormcache()
    def _get_rule_ids(self):
        return self.sudo().search([('active', '=', True)])._ids

    @api.model
    def _get_rules(self):
        """ The targets in use, in their order. Asked for at every change of
        a lead: nothing is read while there is no target. """
        rules = self.sudo().browse(self._get_rule_ids())
        return rules - self.browse(self.env.context.get('om_response_deleted_rules', []))

    def _find(self, lead, hand_made=False):
        """ The first of these targets that is for ``lead``. """
        for rule in self:
            if ((not rule.company_id or not lead.company_id or rule.company_id == lead.company_id)
                    and (not rule.team_ids or lead.team_id in rule.team_ids)
                    and (not rule.tag_ids or rule.tag_ids & lead.tag_ids)
                    and (not rule.source_ids or lead.source_id in rule.source_ids)
                    and (lead.priority or '0') >= rule.priority
                    and (rule.hand_made or not hand_made)):
                return rule
        return self.browse()

    def action_view_responses(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_crm_response.om_crm_response_action_report')
        action.update(domain=[('rule_id', '=', self.id)], context={})
        return action
