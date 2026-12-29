from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command, Domain
from odoo.tools import format_date
from odoo.tools.misc import clean_context

OPEN_STATES = ('draft', 'review', 'approved')

# Set by the buttons of the change, never by who writes on it.
PROTECTED_FIELDS = {
    'code', 'state', 'root_bom_id', 'new_bom_id', 'tz_company_id', 'base_snapshot', 'new_snapshot',
    'submitted_snapshot', 'submission', 'approval_ids', 'contributor_ids', 'refusal', 'problem', 'applied_date',
    'applied_uid',
}


class OmMrpChange(models.Model):
    """ A change of a bill of materials: a proposal (an archived copy of the revision in use, edited freely), its
    approvals, and the moment it becomes the revision in use. """
    _name = 'om.mrp.change'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Engineering Change"
    _order = 'id desc'
    _rec_names_search = ('code', 'name', 'product_tmpl_id')
    _check_company_auto = True

    name = fields.Char(string="Title", required=True, tracking=True)
    code = fields.Char(string="Number", readonly=True, copy=False)
    state = fields.Selection([
        ('draft', "In Preparation"),
        ('review', "To Approve"),
        ('approved', "Approved"),
        ('done', "In Use"),
        ('cancel', "Cancelled"),
    ], string="Status", default='draft', required=True, readonly=True, copy=False, tracking=True, index=True,
        group_expand=True)
    is_open = fields.Boolean(compute='_compute_is_open', search='_search_is_open')
    base_bom_id = fields.Many2one(
        'mrp.bom', string="Bill of Materials", required=True, index=True, ondelete='restrict', check_company=True,
        help="The revision in use the proposal starts from.")
    root_bom_id = fields.Many2one(
        'mrp.bom', string="First Revision", readonly=True, copy=False, index=True, ondelete='restrict')
    new_bom_id = fields.Many2one(
        'mrp.bom', string="Proposed Bill of Materials", readonly=True, copy=False, index=True, ondelete='restrict')
    restored_bom_id = fields.Many2one(
        'mrp.bom', string="Brings Back", copy=False, index='btree_not_null', ondelete='restrict',
        help="The earlier revision the proposal is a copy of.")
    product_tmpl_id = fields.Many2one(related='base_bom_id.product_tmpl_id', string="Product", store=True, index=True)
    company_id = fields.Many2one(related='base_bom_id.company_id', store=True, index=True)
    revision = fields.Integer(related='new_bom_id.om_revision', string="New Revision")
    base_revision = fields.Integer(related='base_bom_id.om_revision', string="Revision Changed")
    reason = fields.Html(string="Reason and Description")
    user_id = fields.Many2one(
        'res.users', string="Responsible", default=lambda self: self.env.user, tracking=True,
        domain="[('share', '=', False)]")
    effective_date = fields.Date(
        copy=False, tracking=True,
        help="The approved change is put in use by itself on this day, in the timezone of the company. Without a "
             "date it waits for the Put in Use button.")
    tz_company_id = fields.Many2one(
        'res.company', string="Company of the Effective Date", readonly=True, copy=False)

    approval_ids = fields.One2many('om.mrp.change.approval', 'change_id', string="Approvals", readonly=True)
    can_agree = fields.Boolean(compute='_compute_can_agree')
    contributor_ids = fields.Many2many(
        'res.users', 'om_mrp_change_contributor_rel', string="Prepared By", readonly=True, copy=False)
    submission = fields.Integer(readonly=True, copy=False, help="How many times the approvals were asked.")
    refusal = fields.Text(readonly=True, copy=False)
    problem = fields.Text(readonly=True, copy=False, help="Why the change was not put in use on its date.")
    applied_date = fields.Datetime(string="Put in Use On", readonly=True, copy=False)
    applied_uid = fields.Many2one('res.users', string="Put in Use By", readonly=True, copy=False)

    base_snapshot = fields.Json(readonly=True, copy=False, groups='base.group_system')
    new_snapshot = fields.Json(readonly=True, copy=False, groups='base.group_system')
    submitted_snapshot = fields.Json(readonly=True, copy=False, groups='base.group_system')
    comparison = fields.Html(compute='_compute_comparison', compute_sudo=True, sanitize=False)
    has_conflict = fields.Boolean(compute='_compute_comparison', compute_sudo=True)
    conflict = fields.Html(
        string="Changed in the Meantime", compute='_compute_comparison', compute_sudo=True, sanitize=False)
    other_change_ids = fields.Many2many(
        'om.mrp.change', string="Other Open Changes", compute='_compute_other_change_ids')
    draft_order_count = fields.Integer(compute='_compute_draft_order_count')

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for change in self:
            change.display_name = f"{change.code}: {change.name}" if change.code else change.name

    @api.depends('state')
    def _compute_is_open(self):
        for change in self:
            change.is_open = change.state in OPEN_STATES

    def _search_is_open(self, operator, value):
        if operator != 'in':
            return NotImplemented
        domain = Domain.FALSE
        if True in value:
            domain |= Domain('state', 'in', OPEN_STATES)
        if False in value:
            domain |= Domain('state', 'not in', OPEN_STATES)
        return domain

    @api.depends('state', 'approval_ids.state', 'approval_ids.user_ids')
    @api.depends_context('uid')
    def _compute_can_agree(self):
        for change in self:
            change.can_agree = change.state == 'review' and any(
                approval.state == 'pending' and self.env.user in approval.user_ids
                for approval in change.approval_ids)

    @api.depends('state', 'base_bom_id', 'new_bom_id')
    def _compute_comparison(self):
        """ Read from the bills of materials as they are now while the change is open, then from what was kept. """
        for change in self:
            base, proposal = change.base_bom_id, change.new_bom_id
            change.comparison = change.conflict = change.has_conflict = False
            if not proposal:
                continue
            is_open = change.state in OPEN_STATES
            snapshot = proposal._om_plm_snapshot() if is_open or not change.new_snapshot else change.new_snapshot
            title_old = self.env._("Revision %s", base.om_revision)
            title_new = self.env._("Revision %s", proposal.om_revision) if change.state == 'done' \
                else self.env._("Proposed")
            change.comparison = proposal._om_plm_comparison_html(
                change.base_snapshot, snapshot, title_old, title_new)
            if is_open:
                current = change._get_current_bom()
                change.has_conflict = change._get_conflict(current)
                change.conflict = change.has_conflict and proposal._om_plm_comparison_html(
                    change.base_snapshot, current._om_plm_snapshot(),
                    self.env._("When the proposal was made"), self.env._("In use now"))

    @api.depends('state', 'root_bom_id')
    def _compute_other_change_ids(self):
        for change in self:
            change.other_change_ids = self.search([
                ('root_bom_id', '=', change.root_bom_id.id), ('is_open', '=', True),
                ('id', '!=', change._origin.id),
            ]) if change.is_open and change.root_bom_id else False

    def _draft_order_domain(self):
        self.ensure_one()
        earlier = self.root_bom_id._om_plm_family().filtered(lambda bom: bom.om_revision_state == 'old')
        return Domain('state', '=', 'draft') & Domain('bom_id', 'in', earlier.ids)

    def _compute_draft_order_count(self):
        for change in self:
            change.draft_order_count = change.state == 'done' and self.env['mrp.production'].search_count(
                change._draft_order_domain())

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        values = []
        for vals in vals_list:
            self._check_protected(vals)
            base = self.env['mrp.bom'].browse(vals.get('base_bom_id') or self.env.context.get('default_base_bom_id'))
            restored = self.env['mrp.bom'].browse(vals.get('restored_bom_id'))
            self._check_bom(base, restored)
            # every value set here, so that no default of the context takes its place
            values.append({
                **vals,
                'base_bom_id': base.id,
                'restored_bom_id': restored.id,
                'code': self.env['ir.sequence'].sudo().next_by_code('om.mrp.change'),
                'state': 'draft',
                'root_bom_id': base._om_plm_root().id,
                'tz_company_id': (base.company_id or self.env.company).id,
                'contributor_ids': [Command.set(self.env.user.ids)],
                'approval_ids': False,
                'submission': 0,
                **dict.fromkeys((
                    'new_bom_id', 'base_snapshot', 'new_snapshot', 'submitted_snapshot', 'refusal', 'problem',
                    'applied_date', 'applied_uid'), False),
            })
        changes = super(OmMrpChange, self.sudo()).create(values).sudo(self.env.su)
        for change in changes:
            change.check_access('create')
            change.sudo()._make_proposal()
        return changes

    def write(self, vals):
        self._check_protected(vals)
        if not self.env.su:
            if {'base_bom_id', 'restored_bom_id'} & vals.keys():
                raise UserError(self.env._("The bill of materials of a change is set when the change is created."))
            if 'effective_date' in vals and any(not change.is_open for change in self):
                raise UserError(self.env._("The effective date of a closed change cannot be edited."))
        res = super().write(vals)
        if 'effective_date' in vals:
            self.sudo()._proposal_edited(self.env.user)
        return res

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        for change, vals in zip(self, vals_list, strict=True):
            # a new proposal, from the revision in use today
            vals['base_bom_id'] = change.root_bom_id._om_plm_current().id
            if 'name' not in (default or {}):
                vals['name'] = self.env._("%s (copy)", change.name)
        return vals_list

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        for change in self:
            if change.state not in ('draft', 'cancel'):
                raise UserError(self.env._(
                    "%s cannot be deleted: only changes in preparation or cancelled can.", change.display_name))

    def unlink(self):
        proposals = self.sudo().new_bom_id
        res = super().unlink()
        proposals.unlink()
        return res

    @api.model
    def _check_protected(self, vals):
        if not self.env.su and (names := PROTECTED_FIELDS & vals.keys()):
            raise AccessError(self.env._(
                "These values are set by the buttons of the engineering change: %s.",
                ', '.join(self._fields[name].string for name in sorted(names))))

    @api.model
    def _check_bom(self, base, restored):
        if not base:
            raise UserError(self.env._("Choose the bill of materials to change."))
        (base | restored).check_access('read')
        if base.om_revision_state != 'current' or not base.active:
            raise UserError(self.env._(
                "%s is not in use: a change starts from the revision in use.", base.display_name))
        if restored and (restored.om_revision_state != 'old' or restored._om_plm_root() != base._om_plm_root()):
            raise UserError(self.env._("%(old)s is not an earlier revision of %(bom)s.",
                                       old=restored.display_name, bom=base.display_name))

    # ------------------------------------------------------------------
    # Proposal
    # ------------------------------------------------------------------

    def _make_proposal(self, source=None):
        """ The proposal as a copy of `source`, by default of what the change starts from """
        self.ensure_one()
        previous = self.new_bom_id
        source = (source or self.restored_bom_id or self.base_bom_id).with_env(
            self.env(context=clean_context(self.env.context)))
        proposal = source._om_plm_new_proposal(self.root_bom_id)
        self.write({'new_bom_id': proposal.id, 'base_snapshot': self.base_bom_id._om_plm_snapshot()})
        previous.unlink()

    def _get_current_bom(self):
        self.ensure_one()
        return self.sudo().root_bom_id._om_plm_current()

    def _get_conflict(self, current):
        """ :return: whether what the proposal would replace is not what it was made from """
        self.ensure_one()
        return current != self.base_bom_id or not current.active or bool(
            current._om_plm_differences(self.base_snapshot, current._om_plm_snapshot()))

    def _get_submission(self):
        """ :return: what the approvers agree on """
        self.ensure_one()
        return {
            'content': self.new_bom_id._om_plm_snapshot(),
            'base': self.base_bom_id.id,
            'date': fields.Date.to_string(self.effective_date) or False,
        }

    def _is_as_submitted(self):
        self.ensure_one()
        asked, now = self.submitted_snapshot, self._get_submission()
        return bool(asked) and asked['base'] == now['base'] and asked['date'] == now['date'] \
            and not self.new_bom_id._om_plm_differences(asked['content'], now['content'])

    def _proposal_edited(self, user):
        """ Called after an edit of the proposal or of its date: an approval is given to one content only. """
        for change in self.filtered('is_open'):
            if user not in change.contributor_ids:
                change.contributor_ids = [Command.link(user.id)]
            if change.state != 'draft' and not change._is_as_submitted():
                change._reset_approvals()
                change.message_post(body=self.env._(
                    "%s edited the proposal: the approvals are to be asked again.", user.name))

    def _reset_approvals(self):
        self.ensure_one()
        self._close_activities()
        self.approval_ids.write({'state': 'pending', 'user_id': False, 'date': False})
        self.write({'state': 'draft', 'submitted_snapshot': False, 'problem': False})

    # ------------------------------------------------------------------
    # Approvals
    # ------------------------------------------------------------------

    def action_submit(self):
        self.check_access('write')
        for change in self.sudo():
            if change.state != 'draft':
                raise UserError(self.env._("%s is not in preparation.", change.display_name))
            change._check_no_conflict()
            if not change.new_bom_id._om_plm_differences(change.base_snapshot, change.new_bom_id._om_plm_snapshot()):
                raise UserError(self.env._("The proposal is the same as the revision in use: edit it first."))
            if change.effective_date and change.effective_date < change.tz_company_id._get_company_today():
                raise UserError(self.env._("The effective date is in the past."))
            approvals = self.env['om.mrp.change.approver']._prepare_approvals(change)
            change.write({
                'state': 'review',
                'submission': change.submission + 1,
                'submitted_snapshot': change._get_submission(),
                'refusal': False,
                'problem': False,
                'contributor_ids': [Command.link(self.env.uid)],
                'approval_ids': [Command.clear(), *(Command.create(values) for values in approvals)],
            })
            for approval in change.approval_ids:
                if not approval._get_possible_users():
                    raise UserError(self.env._(
                        "Nobody can give the approval \"%s\": its approvers are archived, or prepared the change "
                        "themselves. Ask an administrator of the engineering changes.", approval.name))
            change._schedule_approvals()
        return True

    def _schedule_approvals(self):
        self.ensure_one()
        for user in self.approval_ids.filtered(lambda a: a.state == 'pending')._get_possible_users():
            self.activity_schedule(
                'om_mrp_plm.mail_activity_type_approval', user_id=user.id,
                summary=self.env._("Approve %s", self.code))

    def _close_activities(self, user=None):
        activity_type = self.env.ref('om_mrp_plm.mail_activity_type_approval', raise_if_not_found=False)
        self.activity_ids.filtered(
            lambda a: a.activity_type_id == activity_type and (not user or a.user_id == user)).unlink()

    def action_agree(self):
        """ `om_submission` of the context: the one shown on the screen, an older one is refused. """
        self.check_access('read')
        user = self.env.user
        for change in self.sudo():
            approvals = change._get_user_approvals(user)
            seen = self.env.context.get('om_submission')
            if seen and seen != change.submission:
                raise UserError(self.env._("The proposal was edited since you opened it: read it again."))
            if not change._is_as_submitted():
                raise UserError(self.env._(
                    "The proposal is not the one submitted any more: the approvals have to be asked again."))
            change._check_no_conflict()
            allowed = approvals.filtered(lambda a: user in a._get_possible_users())
            if not allowed:
                raise UserError(self.env._("You prepared this change: somebody else has to approve it."))
            allowed.write({'state': 'agreed', 'user_id': user.id, 'date': fields.Datetime.now()})
            change.message_post(body=self.env._(
                "%(user)s agreed: %(approvals)s.", user=user.name, approvals=', '.join(allowed.mapped('name'))))
            change._close_activities()
            if all(approval.state == 'agreed' for approval in change.approval_ids):
                change.state = 'approved'
            else:
                change._schedule_approvals()
        return True

    def _get_user_approvals(self, user):
        self.ensure_one()
        if self.state != 'review':
            raise UserError(self.env._("%s is not waiting for approvals.", self.display_name))
        approvals = self.approval_ids.filtered(lambda a: a.state == 'pending' and user in a.user_ids)
        if not approvals:
            raise AccessError(self.env._("You are not one of the approvers still asked for %s.", self.display_name))
        return approvals

    def _open_reason(self, mode, title):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': 'om.mrp.change.reason',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_change_id': self.id, 'default_mode': mode},
        }

    def action_refuse(self):
        return self._open_reason('refuse', self.env._("Refuse the Change"))

    def _refuse(self, reason):
        self.check_access('read')
        user = self.env.user
        change = self.sudo()
        change._get_user_approvals(user)
        change._reset_approvals()
        change.refusal = self.env._("%(user)s: %(reason)s", user=user.name, reason=reason)
        change.message_post(
            body=self.env._("Refused by %(user)s: %(reason)s", user=user.name, reason=reason),
            partner_ids=change.user_id.partner_id.ids)

    def action_back_to_draft(self):
        """ Also opens a cancelled change again """
        self.check_access('write')
        for change in self.sudo():
            if change.state == 'done':
                raise UserError(self.env._("%s is in use.", change.display_name))
            change._reset_approvals()
        return True

    def action_cancel(self):
        self.check_access('write')
        for change in self.sudo():
            if change.state == 'done':
                raise UserError(self.env._("%s is in use.", change.display_name))
            change._reset_approvals()
            change.write({'state': 'cancel', 'new_snapshot': change.new_bom_id._om_plm_snapshot()})
        return True

    # ------------------------------------------------------------------
    # The bill of materials changed in the meantime
    # ------------------------------------------------------------------

    def _check_no_conflict(self):
        self.ensure_one()
        if self._get_conflict(self._get_current_bom()):
            raise UserError(self.env._(
                "%s: the bill of materials in use was changed since the proposal was made. Open the change to see "
                "what is different, then start again from it or keep the proposal.", self.display_name))

    def _check_can_follow(self):
        """ :return: the revision in use, for the proposal to start from """
        self.ensure_one()
        if self.state not in OPEN_STATES:
            raise UserError(self.env._("%s is closed.", self.display_name))
        current = self._get_current_bom()
        if not current.active:
            raise UserError(self.env._("%s is archived: unarchive it first.", current.display_name))
        return current

    def action_start_again(self):
        """ The proposal is made again from the revision in use. What it contained is kept in the discussion. """
        self.check_access('write')
        for change in self.sudo():
            current = change._check_can_follow()
            change.invalidate_recordset(['comparison'])
            lost = change.comparison
            change._reset_approvals()
            change.write({'base_bom_id': current.id, 'restored_bom_id': False})
            change._make_proposal(current)
            change.message_post(body=self.env._("New proposal, from the revision in use. The previous one was:"))
            if lost:
                change.message_post(body=lost)
        return True

    def action_keep_proposal(self):
        return self._open_reason('keep', self.env._("Keep the Proposal"))

    def _keep_proposal(self, reason):
        """ The proposal stays as it is and will replace what is in use now, what it undoes being written down """
        self.check_access('write')
        change = self.sudo()
        current = change._check_can_follow()
        change.invalidate_recordset(['conflict'])
        undone = change.conflict
        change._reset_approvals()
        change.write({'base_bom_id': current.id, 'base_snapshot': current._om_plm_snapshot()})
        fixed = {name: current[name].id for name in ('product_tmpl_id', 'product_id', 'company_id')
                 if change.new_bom_id[name] != current[name]}
        if fixed:
            change.new_bom_id.write(fixed)
        change.message_post(body=self.env._(
            "%(user)s kept the proposal although the bill of materials was changed in the meantime: %(reason)s",
            user=self.env.user.name, reason=reason))
        if undone:
            change.message_post(body=undone)

    # ------------------------------------------------------------------
    # Put in use
    # ------------------------------------------------------------------

    def _is_due(self):
        self.ensure_one()
        return not self.effective_date or self.effective_date <= self.tz_company_id._get_company_today()

    def action_put_in_use(self):
        self.check_access('write')
        for change in self:
            change.sudo()._put_in_use(self.env.user)
        return True

    def _put_in_use(self, user):
        """ The proposal becomes the revision in use. The orders made from the earlier revision keep it. """
        self.ensure_one()
        old, new = self.base_bom_id, self.new_bom_id
        self.lock_for_update(allow_referencing=True)
        (old | new).lock_for_update(allow_referencing=True)
        if self.state != 'approved':
            raise UserError(self.env._("%s is not approved.", self.display_name))
        if not self._is_due():
            raise UserError(self.env._("%(change)s is for %(date)s.", change=self.display_name,
                                       date=format_date(self.env, self.effective_date)))
        if not self.approval_ids or any(approval.state != 'agreed' for approval in self.approval_ids):
            raise UserError(self.env._("%s still waits for approvals.", self.display_name))
        if not self._is_as_submitted():
            raise UserError(self.env._(
                "%s: the proposal is not the one that was approved. Ask the approvals again.", self.display_name))
        self._check_no_conflict()

        now = fields.Datetime.now()
        number = max(old._om_plm_family().mapped('om_revision')) + 1
        new_snapshot = new._om_plm_snapshot()
        old.write({'active': False, 'om_revision_state': 'old', 'om_revision_until': now})
        old.flush_recordset()
        new.write({
            'active': True,
            'om_revision_state': 'current',
            'om_revision': number,
            'om_revision_from': now,
            'sequence': old.sequence,
            'om_change_control': old.om_change_control,
        })
        new.flush_recordset()
        if new.type == 'phantom':
            new.check_kit_has_not_orderpoint()
        self.write({
            'state': 'done', 'applied_date': now, 'applied_uid': user.id, 'new_snapshot': new_snapshot,
            'problem': False,
        })
        self._carry_over(old, new)
        new.message_post(body=self.env._(
            "Revision %(number)s in use, from %(change)s.", number=number, change=self._get_html_link()))
        old.message_post(body=self.env._(
            "Replaced by revision %(number)s, from %(change)s.", number=number, change=self._get_html_link()))

    @api.model
    def _linked_fields(self):
        """ :return: the fields of other models that follow the revision in use, when their module is installed:
                     a many2one moves to it, a many2many gets it next to the earlier ones """
        return [
            ('stock.warehouse.orderpoint', 'bom_id'),
            ('account.analytic.account', 'bom_ids'),
            ('om.quality.point', 'operation_ids'),
        ]

    def _carry_over(self, old, new):
        """ What pointed to the earlier revision, or to its operations, for the orders to come """
        self.ensure_one()
        by_key = {}
        for operation in self.restored_bom_id.operation_ids | old.operation_ids:
            by_key[operation._om_plm_get_key()] = operation
        earlier = {operation: by_key.get(operation._om_plm_get_key(), operation.browse())
                   for operation in new.operation_ids}
        for model_name, field_name in self._linked_fields():
            Model = self.env.get(model_name)
            if Model is None or field_name not in Model._fields:
                continue
            field = Model._fields[field_name]
            targets = earlier if field.comodel_name == 'mrp.routing.workcenter' else {new: old}
            for target, sources in targets.items():
                records = Model.sudo().with_context(active_test=False).search([(field_name, 'in', sources.ids)])
                if field.type == 'many2many':
                    records.write({field_name: [Command.link(target.id)]})
                elif records:
                    records.write({field_name: target.id})
        # a computed duration goes on from the work orders of the earlier revision
        for operation, previous in earlier.items():
            if operation.time_mode == previous.time_mode == 'auto' \
                    and operation.workcenter_id == previous.workcenter_id \
                    and operation.time_cycle_manual == previous.time_cycle_manual:
                operation.time_cycle_manual = previous.time_cycle

    @api.model
    def _cron_put_in_use(self):
        """ The approved changes whose day has come. What was done is not done twice: it is not approved any more. """
        latest = fields.Date.today() + timedelta(days=1)  # already tomorrow somewhere
        changes = self.search([
            ('state', '=', 'approved'), ('effective_date', '!=', False), ('effective_date', '<=', latest),
        ], order='effective_date, id').filtered(lambda change: change._is_due())
        self.env['ir.cron']._commit_progress(remaining=len(changes))
        for change in changes:
            change = change.try_lock_for_update(allow_referencing=True).filtered_domain([('state', '=', 'approved')])
            if change:
                try:
                    with self.env.cr.savepoint():
                        change._put_in_use(self.env.user)
                except UserError as error:
                    change.invalidate_recordset()
                    change._report_problem(str(error))
            if not self.env['ir.cron']._commit_progress(1):
                break

    def _report_problem(self, message):
        """ Said once, not at every run """
        self.ensure_one()
        if self.problem == message:
            return
        self.problem = message
        self.message_post(body=self.env._("Not put in use on its date: %s", message))
        if self.user_id.active:
            self.activity_schedule(
                'mail.mail_activity_data_todo', user_id=self.user_id.id,
                summary=self.env._("%s could not be put in use", self.code), note=message)

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    def action_open_proposal(self):
        self.ensure_one()
        return self.new_bom_id._get_records_action(name=self.new_bom_id.display_name, context={})

    def action_open_base(self):
        self.ensure_one()
        return self.base_bom_id._get_records_action(name=self.base_bom_id.display_name, context={})

    def action_where_used(self):
        self.ensure_one()
        return self.base_bom_id.action_om_where_used()

    def action_open_draft_orders(self):
        self.ensure_one()
        wizard = self.env['om.mrp.change.orders'].create({
            'change_id': self.id,
            'production_ids': [Command.set(self.env['mrp.production'].search(self._draft_order_domain()).ids)],
        })
        return wizard._get_records_action(name=self.env._("Draft Orders"), target='new')
