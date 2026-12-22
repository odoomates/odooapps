# Per model rules of a profile: R/C/U/D, record filters and model scoped UI switches.
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.osv import expression
from odoo.tools.safe_eval import safe_eval

from .grants import SENSITIVE_PREFIXES

# the general filter first: it is ANDed with the per operation one
DOMAIN_FIELDS = ('domain', 'domain_read', 'domain_write', 'domain_create',
                 'domain_unlink')
# One-click record filters. They reach the user's data through a join, or through
# a field whose change clears the caches (res_users.py), so they do not go stale.
OWNER_FIELDS = ('user_id', 'invoice_user_id')
DRAFT_DOMAIN = "[('state', '=', 'draft')]"


def own_domain(field_name):
    # uid rather than user.id: the client's filter editor only knows uid
    return "[('%s', '=', uid)]" % field_name


GRANT_RIGHTS = {'read': 'grant_read', 'write': 'grant_write', 'create': 'grant_create', 'unlink': 'grant_unlink'}
# what a rule opens beyond Odoo: exported with the rule when it opens anything
GRANT_FIELDS = ('beyond_records', *GRANT_RIGHTS.values(), 'grant_company_scope', 'grant_confirmed')

DOMAIN_FIELD_OF_OPERATION = {
    'read': 'domain_read',
    'write': 'domain_write',
    'create': 'domain_create',
    'unlink': 'domain_unlink',
}


class OmAccessRightsMixin(models.AbstractModel):
    """ The four rights and the switches of some data: a model line sets them on
    one model, a menu line on the data of its whole branch. """
    _name = 'om.access.rights.mixin'
    _description = 'Access Rights and Restrictions'

    perm_read = fields.Boolean(string='Read', default=True)
    perm_write = fields.Boolean(string='Edit', default=True)
    perm_create = fields.Boolean(string='Create', default=True)
    perm_unlink = fields.Boolean(string='Delete', default=True)

    hide_chatter = fields.Boolean(string='Hide Chatter')
    hide_export = fields.Boolean(string='Block Export')
    hide_import = fields.Boolean(string='Block Import')
    hide_archive = fields.Boolean(string='Block Archiving')
    hide_duplicate = fields.Boolean(string='Block Duplication')
    hide_print = fields.Boolean(string='Hide Print Menu')
    hide_action_menu = fields.Boolean(string='Hide Action Menu')
    hide_send_message = fields.Boolean(string='Hide Send Message')
    hide_log_note = fields.Boolean(string='Hide Log Note')
    hide_followers = fields.Boolean(string='Hide Followers')
    hide_attachments = fields.Boolean(string='Hide Attachments')
    hide_activities = fields.Boolean(string='Hide Activities')


class OmAccessProfileModel(models.Model):
    _name = 'om.access.profile.model'
    _inherit = ['om.access.history.mixin', 'om.access.rights.mixin']
    _description = 'Access Profile Model Rule'
    _order = 'profile_id, model, id'

    _clear_cache_name = 'default'

    profile_id = fields.Many2one(
        'om.access.profile', required=True, ondelete='cascade', index=True)
    model_id = fields.Many2one('ir.model', string='Model', required=True, ondelete='cascade')
    model = fields.Char(
        string='Technical Name', related='model_id.model', store=True, index=True)

    domain = fields.Char(
        string='Record Filter',
        help="Only the records matching it can be seen and changed, by every operation. Click New "
             "Rule, choose a field, say Project, and pick the values by name.")
    domain_read = fields.Char(
        string='Read Filter',
        help="Narrows the records the user may read, on top of the general "
             "filter. Leave it empty to read everything the general filter allows.")
    domain_write = fields.Char(
        string='Edit Filter',
        help="Narrows the records the user may edit. This is how you say "
             "'may only edit draft records' without hiding the others.")
    domain_create = fields.Char(
        string='Create Filter',
        help="The records the user creates must match this filter.")
    domain_unlink = fields.Char(
        string='Delete Filter',
        help="Narrows the records the user may delete.")

    available_presets = fields.Char(compute='_compute_available_presets')

    # opening more than Odoo does (grants.py); all off, the rule only narrows
    beyond_records = fields.Selection(
        [('no', 'No, only narrow what Odoo shows'),
         ('read', 'Yes, to see them'),
         ('write', 'Yes, to see and change them')],
        string='Open Records Odoo Hides', default='no', required=True,
        help="Odoo often limits a group to its own documents. This opens every record matching the filter "
             "of this rule, for the users whose groups already give the right on this data.")
    grant_read = fields.Boolean(string='Give Read')
    grant_create = fields.Boolean(string='Give Create')
    grant_write = fields.Boolean(string='Give Edit')
    grant_unlink = fields.Boolean(string='Give Delete')
    grant_company_scope = fields.Selection(
        [('branches', 'Their companies and the branches among them'),
         ('parent', 'Only the parent companies, not their branches')],
        string='Companies', default='branches', required=True,
        help="Never beyond the companies allowed on the user: a branch not ticked on the user stays closed.")
    grant_confirmed = fields.Boolean(
        string='I understand that these users get more than Odoo gives them')
    grants_more = fields.Boolean(compute='_compute_grants_more', store=True)
    grantable = fields.Boolean(compute='_compute_grantable')
    has_branches = fields.Boolean(compute='_compute_has_branches')
    grant_warning = fields.Html(compute='_compute_grant_warning', sanitize=False)

    _sql_constraints = [
        ('unique_model', 'UNIQUE(profile_id, model_id)',
         'A profile can only carry one rule per model.'),
    ]

    # a rule can take the access profiles away from the last administrator
    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.profile_id._check_last_administrator()
        return lines

    def write(self, vals):
        # from any screen, changing what a rule gives needs a new confirmation
        changed = self.browse()
        if 'grant_confirmed' not in vals:
            changed = self.filtered(lambda line: line.grants_more and line._om_changes_grants(vals))
        result = super().write(vals)
        self.profile_id._check_last_administrator()
        changed = changed.filtered('grants_more')
        if changed:
            changed.grant_confirmed = False  # refused by _check_grants
        return result

    @api.constrains('domain', 'domain_read', 'domain_write', 'domain_create',
                    'domain_unlink', 'model_id')
    def _check_domain(self):
        eval_context = self.env['om.access.profile']._om_eval_context()
        for line in self:
            model = self.env[line.sudo().model_id.model].sudo()
            for field_name in DOMAIN_FIELDS:
                raw = (line[field_name] or '').strip()
                if not raw:
                    continue
                try:
                    expression.expression(safe_eval(raw, eval_context), model)
                except Exception as error:  # noqa: BLE001
                    raise ValidationError(_(
                        "Invalid %(filter)s on %(model)s: %(error)s",
                        filter=self._fields[field_name].string,
                        model=line.model_id.model, error=error)) from error

    #
    # opening more than Odoo does
    #

    @api.depends('beyond_records', *GRANT_RIGHTS.values())
    def _compute_grants_more(self):
        for line in self:
            line.grants_more = line.beyond_records in ('read', 'write') or any(
                line[name] for name in GRANT_RIGHTS.values())

    @api.depends('model_id')
    def _compute_grantable(self):
        for line in self:
            name = line.model_id.model
            line.grantable = bool(name) and name in self.env and self.env[name]._om_grantable()

    def _compute_has_branches(self):
        self.has_branches = bool(self.env['res.company'].sudo().search_count([('parent_id', '!=', False)], limit=1))

    def _om_grants(self):
        """ {operation: (records beyond the record rules, right, company scope)}.
        A right the rule itself takes away is not given. """
        self.ensure_one()
        if not self.grants_more:
            return {}
        beyond = {'read': ('read',), 'write': tuple(GRANT_RIGHTS)}.get(self.beyond_records, ())
        return {
            operation: (operation in beyond, bool(self[right]), self.grant_company_scope or 'branches')
            for operation, right in GRANT_RIGHTS.items()
            if self['perm_%s' % operation] and (operation in beyond or self[right])}

    @api.constrains('model_id', 'grant_confirmed', 'beyond_records', *GRANT_RIGHTS.values())
    def _check_grants(self):
        for line in self.filtered('grants_more'):
            if not line.grantable:
                raise ValidationError(_(
                    "%s cannot be opened by a profile: it holds the administration, secrets or private "
                    "messages of the database.", line.model_id.name))
            if not line.grant_confirmed:
                raise ValidationError(_(
                    "The data rule on %s gives users more than Odoo does. Change it in the rule itself: read "
                    "the warning and tick the confirmation.", line.model_id.name))

    def _om_changes_grants(self, vals):
        self.ensure_one()
        given = (*DOMAIN_FIELDS, 'model_id', 'beyond_records', 'grant_company_scope', *GRANT_RIGHTS.values())
        for name in given:
            current = self._fields[name].convert_to_write(self[name], self)
            if name in vals and (current or False) != (vals[name] or False):
                return True
        # taking a right away gives nothing more
        return any(vals.get(f'perm_{operation}') and not self[f'perm_{operation}'] for operation in GRANT_RIGHTS)

    @api.onchange(*DOMAIN_FIELDS, *(f'perm_{operation}' for operation in GRANT_RIGHTS), 'beyond_records',
                  'grant_company_scope', *GRANT_RIGHTS.values())
    def _onchange_grants(self):
        # what was confirmed is no longer what the rule gives
        self.grant_confirmed = False
        if not any(self[name] for name in GRANT_RIGHTS.values()):
            return
        # nothing can be done on records that cannot be read
        self.grant_read = True

    @api.depends('model_id', 'domain', 'domain_read', 'beyond_records', 'grant_company_scope',
                 *GRANT_RIGHTS.values())
    def _compute_grant_warning(self):
        for line in self:
            line.grant_warning = line.grants_more and line.grantable and line._om_grant_warning()

    def _om_grant_warning(self):
        self.ensure_one()
        model = self.env[self.model_id.model]
        lines = []
        if model._om_company_field():
            lines.append(_("Only in the companies allowed on each user."))
        else:
            lines.append(_("This data has no company: the records of EVERY company will be shown."))
        if any(self[name] for name in GRANT_RIGHTS.values()):
            lines.append(_("It opens the records, not the menus: to show an app, tick it in Menus & Apps."))
        if self.model_id.model.startswith(SENSITIVE_PREFIXES):
            lines.append(_("This is personal data of the employees."))
        if not any((self[name] or '').strip() for name in ('domain', 'domain_read')):
            lines.append(_("The rule has no filter: every record is opened."))
        lines.extend(self._om_grant_counts())
        return Markup('<ul class="mb-0">%s</ul>') % Markup().join(Markup('<li>%s</li>') % line for line in lines)

    def _om_grant_counts(self, limit=5):
        """ What the first users of the profile read today and with the rule. """
        grant = self._om_grants().get('read')
        if not grant:
            return []
        terms = tuple(term for term in ((self.domain or '').strip(), (self.domain_read or '').strip()) if term)
        users = self.profile_id.sudo()._om_members().filtered(lambda user: user.active and not user.share)
        counts = []
        for user in users[:limit]:
            env = self.env(user=user.id, su=False, context=dict(
                self.env.context, allowed_company_ids=user.company_ids.ids))
            effect = env['ir.rule']._om_grant_effect(self.model_id.model, terms, grant[2], grant[1])
            if effect:
                counts.append(_("%(user)s: %(before)s records without this, %(after)s with it.",
                                user=user.name, before=effect[0], after=effect[1]))
        if len(users) > limit:
            counts.append(_("And %s more users.", len(users) - limit))
        return counts

    @api.model
    def _preset_domains(self, model_name):
        """ {preset: (filter field, domain)} for the presets ``model_name`` can take. """
        if not model_name or model_name not in self.env:
            return {}
        model = self.env[model_name]

        def relation(name):
            field = model._fields.get(name)
            return field.comodel_name if field is not None and field.type == 'many2one' else None

        presets = {}
        owner = next((name for name in OWNER_FIELDS if relation(name) == 'res.users'), None)
        if owner:
            presets['own'] = ('domain', own_domain(owner))
        elif relation('employee_id') == 'hr.employee':
            presets['own'] = ('domain', "[('employee_id.user_id', '=', uid)]")
        if relation('team_id') == 'crm.team':
            presets['team'] = ('domain', "['|', ('team_id.user_id', '=', uid), "
                                         "('team_id.member_ids', 'in', [uid])]")
        if relation('company_id') == 'res.company':
            presets['company'] = ('domain', "['|', ('company_id', '=', False), "
                                            "('company_id', 'in', company_ids)]")
        if (relation('warehouse_id') == 'stock.warehouse'
                and 'property_warehouse_id' in self.env['res.users']._fields):
            presets['warehouse'] = ('domain', "[('warehouse_id', '=', user.property_warehouse_id.id)]")
        if 'hr.employee' in self.env:
            # theirs and those of the employees under them, three levels down,
            # through the org chart in SQL: never stale
            if owner:
                chain = [f"{owner}.employee_ids" + '.parent_id' * level + '.user_id' for level in range(1, 4)]
                presets['hierarchy'] = ('domain', "['|', '|', '|', ('%s', '=', uid), %s]" % (
                    owner, ', '.join("('%s', '=', uid)" % path for path in chain)))
            elif relation('employee_id') == 'hr.employee':
                chain = ['employee_id' + '.parent_id' * level + '.user_id' for level in range(4)]
                presets['hierarchy'] = ('domain', "['|', '|', '|', %s]" % ', '.join(
                    "('%s', '=', uid)" % path for path in chain))
        # dates from today: Odoo 18 has no relative dates in domains, the
        # access domains are computed again every day instead (base_model.py)
        if 'create_date' in model._fields:
            for key, start in (('today', 'context_today()'),
                               ('week', 'context_today() - relativedelta(days=context_today().weekday())'),
                               ('month', 'context_today().replace(day=1)'),
                               ('year', 'context_today().replace(month=1, day=1)')):
                presets[key] = ('domain', "[('create_date', '>=', (%s).strftime('%%Y-%%m-%%d'))]" % start)
        state = model._fields.get('state')
        if state is not None and state.type == 'selection' and 'draft' in dict(
                state._description_selection(self.env)):
            presets['draft'] = ('domain_write', DRAFT_DOMAIN)
        return presets

    @api.depends('model_id')
    def _compute_available_presets(self):
        for line in self:
            line.available_presets = ' '.join(self._preset_domains(line.model_id.model))

    def _apply_preset(self, preset):
        for line in self:
            field_name, domain = self._preset_domains(line.model_id.model)[preset]
            values = {field_name: domain}
            if preset == 'draft':
                # what may not be edited may not be deleted either
                values['domain_unlink'] = domain
            line.write(values)
        return self._reopen()

    def _reopen(self):
        # a dialog button returning nothing closes the dialog: reopen the rule
        return self.action_open_rule() if len(self) == 1 else None

    def action_preset_own(self):
        return self._apply_preset('own')

    def action_preset_team(self):
        return self._apply_preset('team')

    def action_preset_company(self):
        return self._apply_preset('company')

    def action_preset_warehouse(self):
        return self._apply_preset('warehouse')

    def action_preset_draft(self):
        return self._apply_preset('draft')

    def action_clear_filters(self):
        self.write(dict.fromkeys(DOMAIN_FIELDS, False))
        return self._reopen()

    def action_open_rule(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.model_id.name,
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(self.env.ref('om_access_manager.om_access_profile_model_view_form').id, 'form')],
            'target': 'new',
        }

    def _om_history_kind(self):
        return _("data rule")

    def _om_history_label(self):
        rights = [label for name, label in (
            ('perm_read', _("Read")), ('perm_create', _("Create")),
            ('perm_write', _("Edit")), ('perm_unlink', _("Delete"))) if self[name]]
        label = '%s: %s' % (self.model_id.name or self.model, ', '.join(rights) or _("no access"))
        if any(self[name] for name in DOMAIN_FIELDS):
            label += ' + %s' % _("record filter")
        if self.grants_more:
            label += ' + %s' % _("GRANTS MORE than Odoo")
        return label

    def _om_only_rights(self):
        """ True when the line holds nothing beyond the four rights and the general filter. """
        self.ensure_one()
        return not self.grants_more and not any(self[name] for name in DOMAIN_FIELDS[1:]) and not any(
            self[name] for name in ('hide_chatter', 'hide_export', 'hide_import',
                                    'hide_archive', 'hide_duplicate', 'hide_print',
                                    'hide_action_menu', 'hide_send_message', 'hide_log_note',
                                    'hide_followers', 'hide_attachments', 'hide_activities'))

    def _set_perms(self, **values):
        return self.write(values)

    def action_set_readonly(self):
        return self._set_perms(perm_write=False, perm_create=False, perm_unlink=False)

    def action_set_full(self):
        return self._set_perms(
            perm_read=True, perm_write=True, perm_create=True, perm_unlink=True)
