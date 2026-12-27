""" Approvals on buttons.

A rule says that a button of a model only runs once someone approved it: a member of a
group, or a given user, and possibly only for the records matching a condition.

The check is made on the server where a person starts the button: in the web client or
through the external API (see approval_gate.py), and for a server action, in the
controllers. Code that runs the same method as part of its own work, a scheduled job for
instance, is not stopped.

An approval is given for the record as it is: it counts for one run, until the record
changes or its time is over.
"""
import re
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError
from odoo.fields import Domain
from odoo.http import request
from odoo.tools.safe_eval import safe_eval

from .om_pen_approval_content import content_marks

APPROVAL_ACTION_TAG = 'om_pen.approval'
SHOWN_RECORDS = 20


class OmPenApprovalRule(models.Model):
    _name = 'om.pen.approval.rule'
    _description = "Approval Rule On A Button"
    _order = 'model, button_name, sequence, id'

    name = fields.Char(string="Description", required=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    model = fields.Char(required=True, index=True)
    button_name = fields.Char(string="Button", required=True,
                              help="The method of an object button, or the id of the action of an action button.")
    button_type = fields.Selection([('object', "Method"), ('action', "Action")], default='object', required=True)
    button_string = fields.Char(string="Button Label")
    group_id = fields.Many2one('res.groups', string="Approved By Group", ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Approved By User", ondelete='cascade')
    domain = fields.Char(string="Only For Records", default='[]',
                         help="The rule applies to the records matching this condition only.")
    validity_days = fields.Integer(string="Valid For (Days)", default=7, required=True,
                                   help="An approval that is not used within this time has to be given again.")
    allow_self_approval = fields.Boolean(
        string="Approvers Can Approve Their Own Requests",
        help="Without it, the person who approved cannot run the button on that approval, and the person who asked "
             "for the approval cannot give it. Tick it when a single person approves and runs the button.")
    entry_ids = fields.One2many('om.pen.approval.entry', 'rule_id', string="Decisions")

    @api.constrains('group_id', 'user_id')
    def _check_approver(self):
        for rule in self:
            if not rule.group_id and not rule.user_id:
                raise UserError(self.env._("An approval rule needs a group or a user to approve."))

    @api.constrains('validity_days')
    def _check_validity_days(self):
        if any(rule.validity_days < 1 for rule in self):
            raise UserError(self.env._("An approval is valid for at least one day."))

    @api.model_create_multi
    def create(self, vals_list):
        rules = super().create(vals_list)
        self.env.transaction.invalidate_ormcache()
        return rules

    def write(self, vals):
        # an approval is given for a button: it does not follow the rule to another one
        moved = self.filtered(lambda rule: any(
            name in vals and rule[name] != vals[name] for name in ('model', 'button_name', 'button_type')))
        moved.entry_ids.sudo().filtered(lambda entry: entry.state == 'approved').valid_until = fields.Datetime.now()
        result = super().write(vals)
        self.env.transaction.invalidate_ormcache()
        return result

    def unlink(self):
        result = super().unlink()
        self.env.transaction.invalidate_ormcache()
        return result

    # ------------------------------------------------------------------
    # which buttons, which records, who
    # ------------------------------------------------------------------

    @api.model
    @api.ormcache()
    def _checked_buttons(self):
        """ The (type, model, button) that need an approval: any other call goes straight on. """
        rules = self.sudo().search([('active', '=', True)])
        return frozenset((rule.button_type, rule.model, rule.button_name) for rule in rules)

    @api.model
    def _is_checked(self, model, method):
        """ Whether a person only starts the method through the check. """
        buttons = self._checked_buttons()
        return bool(buttons) and (('object', model, method) in buttons
                                  or (model == 'ir.actions.server' and method == 'run'))

    @api.model
    def _rules_for(self, button_name, button_type, model=None):
        """ The rules on a button, whatever the context of the caller. """
        domain = [('button_name', '=', str(button_name)), ('button_type', '=', button_type)]
        if model:
            domain.append(('model', '=', model))
        rules = self.with_env(self.env(context={})).sudo().search(domain)
        return rules.filtered(lambda rule: rule.model in self.env)

    def _approver_label(self):
        self.ensure_one()
        return self.user_id.name if self.user_id else self.group_id.display_name

    def _applies_to(self, records):
        """ The records the rule is about. The condition is read in the language of who wrote it. """
        self.ensure_one()
        domain = Domain(safe_eval(self.domain or '[]', {'uid': self.env.uid, 'user': self.env.user}))
        records = records.sudo().with_context(lang=self.write_uid.lang)
        if domain.is_true():
            return records

        def applies(record):
            company = 'company_id' in record._fields and record.company_id
            return record.with_company(company).filtered_domain(domain) if company else record.filtered_domain(domain)

        return records.filtered(applies)

    def _can_approve(self, user=None):
        self.ensure_one()
        user = user or self.env.user
        if self.user_id:
            return self.user_id == user
        return self.group_id in user.all_group_ids

    def _single_approver(self):
        """ Whether one person alone approves, and cannot approve their own requests. """
        self.ensure_one()
        approvers = self.user_id or self.group_id.all_user_ids.filtered(lambda user: user.active and not user.share)
        return len(approvers) == 1 and not self.allow_self_approval

    def _other_approvers(self):
        """ Who can approve, the current user aside. """
        self.ensure_one()
        approvers = self.user_id or self.group_id.all_user_ids.filtered(lambda user: not user.share)
        return approvers.filtered(lambda user: user.active and user != self.env.user)

    # ------------------------------------------------------------------
    # where the approvals stand
    # ------------------------------------------------------------------

    def _standing(self, records):
        """ Where the approval of each record stands for the current user: {record: {rule: (state, decision)}}.

        `approved` lets the button run; every other state says why it does not:
        waiting, rejected, used, expired, changed, own (approved by the user running it).
        """
        own_env = self.env(context={})  # nothing the caller sends counts
        rules = self.with_env(own_env).sudo()
        records = records.with_env(own_env).sudo()
        applying = {rule: rule._applies_to(records) for rule in rules}
        decisions = defaultdict(list)
        for entry in rules.env['om.pen.approval.entry'].search([
            ('rule_id', 'in', rules.ids), ('res_id', 'in', records.ids), ('state', '!=', 'requested'),
        ], order='id desc'):
            decisions[entry.rule_id, entry.res_id].append(entry)
        in_time = {entry.res_id for entries in decisions.values() for entry in entries if entry._in_time()}
        marks = content_marks(records.browse(in_time)) if in_time else {}
        standing = {record: {} for record in records}
        for rule, applied in applying.items():
            for record in records & applied:
                found = None
                for entry in decisions[rule, record.id]:
                    state = entry._standing(marks.get(record.id))
                    if state == 'approved' or not found:
                        found = (state, entry)
                    if state in ('approved', 'rejected'):
                        break
                standing[record][rule] = found or ('waiting', rule.entry_ids.browse())
        return standing

    def _reason(self, state, entry):
        """ The state of an approval in words. """
        self.ensure_one()
        user = entry.user_id.name
        if state == 'approved':
            return self.env._("Approved by %s", user)
        if state == 'rejected':
            return self.env._("Rejected by %s", user)
        if state == 'used':
            return self.env._("The approval by %s was used: a new one is needed", user)
        if state == 'expired':
            return self.env._("The approval by %s is not valid any more: a new one is needed", user)
        if state == 'changed':
            return self.env._("Changed since the approval by %s: a new one is needed", user)
        if state == 'own':
            if self._other_approvers():
                return self.env._("Approved by you: someone else runs the button, or approves too")
            return self.env._("Approved by you: someone else runs the button. You are the only approver: an "
                              "administrator can let approvers approve their own requests, on the approval rule in "
                              "Pen Studio")
        return self.env._("Waiting for %s", self._approver_label())

    # ------------------------------------------------------------------
    # starting a button
    # ------------------------------------------------------------------

    @api.model
    def _record_ids(self, ids):
        """ The ids given by a caller, as the database reads them. """
        if isinstance(ids, (str, bytes)) or not hasattr(ids, '__iter__'):
            ids = [ids]
        try:
            return list(dict.fromkeys(int(id_) for id_ in ids if id_))
        except (TypeError, ValueError) as error:
            raise UserError(self.env._("The records to approve are not recognized.")) from error

    @api.model
    def _start_method(self, records, method, args, run):
        """ Run `method` of the records for a person, once it is approved. """
        starts = []
        rules = self._rules_for(method, 'object', records._name)
        if rules:
            ids = records._ids or (args[0] if args else ())
            starts.append((rules, records.browse(self._record_ids(ids))))
        if records._name == 'ir.actions.server' and method == 'run':
            starts += self._action_starts(records._ids)
        return self._start(starts, run, dialog=request and getattr(request, 'om_pen_approval_dialog', False))

    @api.model
    def _start_action(self, action_ids, run, dialog=False):
        """ Run the server actions for a person, once they are approved. """
        if not self._checked_buttons():
            return run()
        return self._start(self._action_starts(action_ids), run, dialog=dialog)

    @api.model
    def _action_starts(self, action_ids):
        """ The rules on server actions, with the records the caller starts them on.

        They are the rules on the button of the action, and those on the methods its code calls: the entry of
        the Action menu that validates the selected records waits like the button that validates one.
        """
        context = self.env.context
        started_on = context.get('active_model')
        has_ids = context.get('active_ids') or context.get('active_id')
        buttons = self._checked_buttons()
        starts = []
        for action in self.env['ir.actions.server'].sudo().browse(self._record_ids(action_ids)).exists():
            own_model = action.model_id.model
            names, called = self._names_run_by(action)
            for kind, model, name in sorted(buttons):
                if kind == 'action' and name in names:
                    # started on the records of its own model, it is not the button of a rule about another one
                    checked = not (started_on == own_model != model)
                elif kind == 'object' and name in called:
                    checked = has_ids and model in (started_on, own_model)
                else:
                    checked = False
                if checked and model in self.env:
                    # an action works on either of them
                    ids = [*self._record_ids(context.get('active_ids') or ()),
                           *self._record_ids(context.get('active_id') or ())] if started_on == model else []
                    starts.append((self._rules_for(name, kind, model), self.env[model].browse(dict.fromkeys(ids))))
        return starts

    @api.model
    def _names_run_by(self, action):
        """ What a server action runs: itself and the actions it is made of, and the methods their code calls. """
        actions = todo = action
        while todo:
            todo = todo.filtered(lambda act: act.state == 'multi').child_ids - actions
            actions += todo
        code = '\n'.join(act.code or '' for act in actions if act.state == 'code')
        return {str(act.id) for act in actions}, set(re.findall(r'\.\s*(\w+)\s*\(', code))

    @api.model
    def _start(self, starts, run, dialog=False):
        """ Run when the rules let every record through, and take the approvals as used.

        :param starts: [(rules, records)]
        :param dialog: whether the caller can show the approval dialog, returned as an action
        """
        missing, approvals = [], self.env['om.pen.approval.entry'].sudo().browse()
        for rules, records in starts:
            if not rules:
                continue
            existing = records.sudo().exists()
            if not existing:
                raise UserError(self.env._("%s needs an approval: start it from the record to approve.",
                                           rules[0].button_string or rules[0].name))
            for record, standing in rules._standing(existing).items():
                if all(state == 'approved' for state, _entry in standing.values()):
                    approvals += self.env['om.pen.approval.entry'].sudo().union(*(e for _s, e in standing.values()))
                else:
                    missing.append((rules[0], record, standing))
        if missing:
            return self._stop(missing, dialog)
        if not approvals:
            return run()
        # taken before the run, so that two runs at once cannot share an approval
        approvals.write({'used_date': fields.Datetime.now(), 'used_by_id': self.env.uid})
        result = run()
        if isinstance(result, dict) and result.get('type') == 'ir.actions.act_window' and result.get('target') == 'new':
            approvals._give_back_unchanged()
        return result

    @api.model
    def _stop(self, missing, dialog):
        """ Say what is missing: with the approval dialog where it can be shown, else with an error. """
        button = missing[0][0]
        # the other buttons a server action presses come next
        missing = [(rule, record, standing) for rule, record, standing in missing
                   if (rule.model, rule.button_name) == (button.model, button.button_name)]
        action = {
            'type': 'ir.actions.client',
            'tag': APPROVAL_ACTION_TAG,
            'target': 'new',
            'name': self.env._("Approval needed"),
            'params': {'model': button.model, 'res_id': missing[0][1].id,
                       'res_ids': [record.id for _rule, record, _standing in missing[:SHOWN_RECORDS]],
                       'count': len(missing),
                       'button_name': button.button_name, 'button_type': button.button_type},
        }
        if dialog:
            return action
        lines = []
        for _rule, record, standing in missing[:SHOWN_RECORDS]:
            readable = record.sudo(False).with_context(**self.env.context)
            label = readable.display_name if readable.has_access('read') else f'{record._name},{record.id}'
            lines += [f'- {label}: {rule.with_context(**self.env.context)._reason(state, entry)} ({rule.name})'
                      for rule, (state, entry) in standing.items() if state != 'approved']
        if len(missing) > SHOWN_RECORDS:
            lines.append(self.env._("- and %s more", len(missing) - SHOWN_RECORDS))
        message = '\n'.join([self.env._("%s needs an approval first:", button.button_string or button.name), *lines])
        if request and request.httprequest.path.startswith('/web/'):
            raise RedirectWarning(message, action, self.env._("See the approvals"))
        raise UserError(message)

    @api.model
    def _is_checked_action(self, action):
        """ Whether a web client action, by id or by path, is a server action with a rule. """
        if not action:
            return False
        if isinstance(action, str) and not action.isdigit():
            if '.' in action:
                record = self.env.ref(action, raise_if_not_found=False)
                action = record.id if record and record._name.startswith('ir.actions.') else 0
            else:
                action = self.env['ir.actions.actions'].sudo().search([('path', '=', action)], limit=1).id
        return bool(self._rules_for(int(action), 'action')) if action else False

    # ------------------------------------------------------------------
    # the approval dialog
    # ------------------------------------------------------------------

    @api.model
    def _record_to_approve(self, model, res_id):
        record = self.env[model].browse(int(res_id)).exists()
        if not record:
            raise UserError(self.env._("This record does not exist any more."))
        record.check_access('read')
        return record

    def _asked_by(self, record):
        """ Who asked for the approval of a record since the last decision. """
        self.ensure_one()
        last = self.env['om.pen.approval.entry'].sudo().search(
            [('rule_id', '=', self.id), ('res_id', '=', record.id)], order='id desc', limit=1)
        return last.user_id if last.state == 'requested' else last.user_id.browse()

    @api.model
    def approval_status(self, model, res_id, button_name, button_type=None):
        """ What the approval dialog shows for one record and one button. """
        record = self._record_to_approve(model, res_id)
        rules = []
        standing = self._rules_for(button_name, button_type or 'object', model)._standing(record)
        for rule, (state, entry) in next(iter(standing.values())).items():
            rule = rule.with_context(**self.env.context)
            asked_by = rule._asked_by(record)
            own_request = asked_by == self.env.user and not rule.allow_self_approval
            can_approve = rule._can_approve()
            rules.append({
                'id': rule.id,
                'name': rule.name,
                'approver': rule._approver_label(),
                'state': state,
                'reason': rule._reason(state, entry),
                'asked_by': asked_by.name or '',
                'user': entry.user_id.name or '',
                'date': entry.create_date,
                'valid_until': entry.valid_until if state in ('approved', 'own') else False,
                'can_approve': can_approve and not own_request and state not in ('approved', 'own'),
                'own_request': own_request and can_approve,
            })
        return {'record': record.display_name, 'res_id': record.id, 'button': button_name, 'rules': rules,
                'mark': content_marks(record)[record.id]}

    @api.model
    def approval_decide(self, rule_id, res_id, approved, mark=None):
        """ Approve or reject for a record.

        :param mark: the content of the record the approver was shown, to refuse the approval of another one
        """
        rule = self.sudo().browse(int(rule_id)).exists()
        if not rule:
            raise UserError(self.env._("This approval rule does not exist any more."))
        if not rule._can_approve():
            raise UserError(self.env._("Only %s can decide on this approval.", rule._approver_label()))
        record = self._record_to_approve(rule.model, res_id)
        if approved and not rule.allow_self_approval and rule._asked_by(record) == self.env.user:
            raise UserError(self.env._("You asked for this approval: someone else has to give it."))
        if approved and mark and mark != content_marks(record)[record.id]:
            raise UserError(self.env._("%s was changed in the meantime: check it again before you approve.",
                                       record.display_name))
        if hasattr(record, 'message_post'):
            body = self.env._("%(rule)s: %(decision)s by %(user)s.", rule=rule.name, user=self.env.user.name,
                              decision=self.env._("approved") if approved else self.env._("rejected"))
            record.sudo().message_post(body=body, subtype_xmlid='mail.mt_note')
        self.env['om.pen.approval.entry'].sudo().create({
            'rule_id': rule.id,
            'res_id': record.id,
            'user_id': self.env.uid,
            'state': 'approved' if approved else 'rejected',
            'content_mark': content_marks(record)[record.id] if approved else False,
            'valid_until': fields.Datetime.now() + timedelta(days=rule.validity_days) if approved else False,
        })
        return True

    @api.model
    def approval_request(self, rule_id, res_id):
        """ Ask the approver, with an activity when the record can hold one. """
        rule = self.sudo().browse(int(rule_id)).exists()
        if not rule:
            raise UserError(self.env._("This approval rule does not exist any more."))
        record = self._record_to_approve(rule.model, res_id)
        approver = rule._other_approvers()[:1]
        if not approver and rule._can_approve():
            raise UserError(self.env._("You are the only one who can approve %s. An administrator can let approvers "
                                       "approve their own requests, on the approval rule in Pen Studio.", rule.name))
        if not approver:
            raise UserError(self.env._("Nobody can approve %s yet.", rule.name))
        if hasattr(record, 'activity_schedule'):
            record.sudo().activity_schedule(
                'mail.mail_activity_data_todo', user_id=approver.id,
                summary=self.env._("Approve: %s", rule.name),
                note=self.env._("%(user)s asks for your approval.", user=self.env.user.name))
        elif hasattr(record, 'message_post'):
            record.sudo().message_post(
                body=self.env._("%(user)s asks %(approver)s to approve: %(rule)s.",
                                user=self.env.user.name, approver=approver.name, rule=rule.name),
                partner_ids=approver.partner_id.ids)
        else:
            raise UserError(self.env._("This record can neither hold an activity nor a message: ask %s directly.",
                                       approver.name))
        self.env['om.pen.approval.entry'].sudo().create({
            'rule_id': rule.id, 'res_id': record.id, 'user_id': self.env.uid, 'state': 'requested'})
        return True

    @api.model
    def approval_buttons(self, model):
        """ The buttons of a model that need an approval, to mark them on screen. """
        return [{'name': rule.button_name, 'type': rule.button_type, 'approver': rule._approver_label()}
                for rule in self.sudo().search([('model', '=', model)])]


class OmPenApprovalEntry(models.Model):
    _name = 'om.pen.approval.entry'
    _description = "Approval Decision"
    _order = 'id desc'

    rule_id = fields.Many2one('om.pen.approval.rule', required=True, ondelete='cascade', index=True)
    model = fields.Char(related='rule_id.model', store=True)
    res_id = fields.Many2oneReference(string="Record", model_field='model', required=True, index=True)
    user_id = fields.Many2one('res.users', string="Decided By", required=True)
    state = fields.Selection([('requested', "Asked"), ('approved', "Approved"), ('rejected', "Rejected")],
                             required=True)
    content_mark = fields.Char(string="Approved Content",
                               help="Stands for the content of the record when it was approved.")
    valid_until = fields.Datetime()
    used_date = fields.Datetime(string="Used On")
    used_by_id = fields.Many2one('res.users')

    def _in_time(self):
        """ Whether an approval can still be used, as far as time goes. The rule may have become stricter since. """
        self.ensure_one()
        if self.state != 'approved' or self.used_date or not self.content_mark or not self.valid_until:
            return False
        until = min(self.valid_until, self.create_date + timedelta(days=self.rule_id.validity_days))
        return fields.Datetime.now() < until

    def _standing(self, mark):
        """ Where a decision stands for the current user, `mark` being the content of the record now. """
        self.ensure_one()
        if self.state == 'rejected':
            return 'rejected'
        if self.used_date:
            return 'used'
        if not self._in_time():
            return 'expired'
        if not self.rule_id._can_approve(self.user_id):
            return 'waiting'
        if self.content_mark != mark:
            return 'changed'
        if self.user_id == self.env.user and not self.rule_id.allow_self_approval:
            return 'own'
        return 'approved'

    def _give_back_unchanged(self):
        """ The button only opened a window and did nothing to these records yet: their approval is not used. """
        for model, entries in self.grouped('model').items():
            records = self.with_env(self.env(context={})).env[model].browse(entries.mapped('res_id')).exists()
            marks = content_marks(records)
            entries.filtered(lambda entry, marks=marks: marks.get(entry.res_id) == entry.content_mark).write(
                {'used_date': False, 'used_by_id': False})


class OmPenStudio(models.AbstractModel):
    _inherit = 'om.pen.studio'

    @api.model
    def studio_approval_rules(self, model):
        self._check()
        rules = self.env['om.pen.approval.rule'].with_context(active_test=False).search([('model', '=', model)])
        return [{
            'id': rule.id, 'name': rule.name, 'active': rule.active, 'button_name': rule.button_name,
            'button_type': rule.button_type, 'button_string': rule.button_string or rule.button_name,
            'approver': rule._approver_label(), 'group_id': rule.group_id.id, 'user_id': rule.user_id.id,
            'domain': rule.domain or '[]',
            'validity_days': rule.validity_days, 'allow_self_approval': rule.allow_self_approval,
            'single_approver': rule._single_approver(),
            'decisions': len(rule.entry_ids.filtered(lambda entry: entry.state != 'requested')),
        } for rule in rules]

    @api.model
    def studio_approval_buttons(self, model):
        """ The buttons of the model's form, for picking the one to approve. """
        self._check()
        from lxml import etree
        arch = etree.fromstring(self.env[model].get_view(view_type='form')['arch'])
        buttons, seen = [], set()
        for node in arch.xpath('//button[@name][@type]'):
            key = (node.get('name'), node.get('type'))
            if node.get('type') not in ('object', 'action') or key in seen or node.xpath('ancestor::field'):
                continue
            seen.add(key)
            if node.get('type') == 'action' and not self._is_server_action(node.get('name')):
                # it opens a screen or a report: there is nothing to run
                continue
            buttons.append({'name': node.get('name'), 'type': node.get('type'),
                            'string': node.get('string') or node.get('name')})
        return buttons

    @api.model
    def _is_server_action(self, name):
        """ Whether an action button, by id or by external id, runs a server action. """
        if not str(name).isdigit():
            action = self.env.ref(name, raise_if_not_found=False)
            return bool(action) and action._name == 'ir.actions.server'
        return bool(self.env['ir.actions.server'].sudo().search_count([('id', '=', int(name))]))

    @api.model
    def studio_approval_save(self, model, values):
        self._check_admin()
        vals = {
            'model': model,
            'name': values.get('name') or self.env._(
                "Approval of %s", values.get('button_string') or values.get('button_name')),
            'button_name': values.get('button_name'),
            'button_type': values.get('button_type') or 'object',
            'button_string': values.get('button_string') or False,
            'group_id': values.get('group_id') or False,
            'user_id': values.get('user_id') or False,
            'domain': values.get('domain') or '[]',
        }
        if 'validity_days' in values:
            vals['validity_days'] = int(values['validity_days'] or 0)
        if 'allow_self_approval' in values:
            vals['allow_self_approval'] = bool(values['allow_self_approval'])
        if not vals['button_name']:
            raise UserError(self.env._("Pick the button that needs an approval."))
        if vals['button_type'] == 'action' and not vals['button_name'].isdigit():
            # an action button named by external id runs the action of that id
            vals['button_name'] = str(self.env.ref(vals['button_name']).id)
        if vals['button_type'] == 'action' and not self._is_server_action(vals['button_name']):
            raise UserError(self.env._("This button opens a screen or a report: there is nothing to approve."))
        Rule = self.env['om.pen.approval.rule'].with_context(active_test=False)
        if values.get('id'):
            Rule.browse(int(values['id'])).write(vals)
        else:
            Rule.create(vals)
        return self.studio_approval_rules(model)

    @api.model
    def studio_approval_toggle(self, rule_id, active):
        self._check_admin()
        rule = self.env['om.pen.approval.rule'].with_context(active_test=False).browse(int(rule_id))
        rule.active = bool(active)
        return self.studio_approval_rules(rule.model)

    @api.model
    def studio_approval_delete(self, rule_id):
        self._check_admin()
        rule = self.env['om.pen.approval.rule'].with_context(active_test=False).browse(int(rule_id))
        model = rule.model
        rule.unlink()
        return self.studio_approval_rules(model)

    @api.model
    def studio_users(self):
        self._check()
        return [{'id': user.id, 'name': user.name} for user in self.env['res.users'].search([('share', '=', False)])]
