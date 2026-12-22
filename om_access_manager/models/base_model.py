# Odoo 16 checks the rights on a model in ir.model.access and filters the
# records in ir.rule; both are cached per user, which is where a profile
# subtracts access. Each profile carries its own hidden group, so the caches
# keyed by group sets stay right too.
from odoo import _, api, fields, models, tools
from odoo.exceptions import AccessError, UserError
from odoo.osv import expression
from odoo.tools import config
from odoo.tools.safe_eval import safe_eval

ARCHIVE_FIELDS = frozenset({'active', 'x_active'})


def _operation_label(env, operation):
    return {
        'read': _("read"), 'write': _("edit"), 'create': _("create"), 'unlink': _("delete"),
    }.get(operation, operation)


class IrModelAccess(models.Model):
    _inherit = 'ir.model.access'

    @tools.ormcache('self.env.uid', 'mode')
    def _get_allowed_models(self, mode='read'):
        models_allowed = super()._get_allowed_models(mode)
        rules = self.env['om.access.profile']._resolve(self.env.uid)
        if not rules.enabled:
            return models_allowed
        models_allowed = self._om_with_grants(models_allowed, rules, mode)
        return frozenset(name for name in models_allowed if rules.allows(name, mode))

    @api.model
    def check(self, model, mode='read', raise_exception=True):
        # Odoo 16 builds its error inside check(): say plainly that the profile refused
        if raise_exception and not self.env.su and not super().check(model, mode, raise_exception=False):
            rules = self.env['om.access.profile']._resolve(self.env.uid)
            if rules.enabled and not rules.allows(model, mode):
                raise AccessError(_(
                    "Your access profile does not allow you to %(operation)s %(model)s.\n\n"
                    "Ask your administrator if you need to.",
                    operation=_operation_label(self.env, mode),
                    model=self.env['ir.model']._get(model).name or model))
        return super().check(model, mode, raise_exception=raise_exception)

    def _om_core_allows(self, model, mode):
        """ Whether Odoo's own rights, without the profiles, allow ``mode`` on ``model``. """
        return model in super()._get_allowed_models(mode)


class IrRule(models.Model):
    _inherit = 'ir.rule'

    @api.model
    @tools.conditional(
        'xml' not in config['dev_mode'],
        tools.ormcache('self.env.uid', 'self.env.su', 'model_name', 'mode',
                       'tuple(self._compute_domain_context_values())', 'self._om_today()'),
    )
    def _compute_domain(self, model_name, mode="read"):
        domain = super()._compute_domain(model_name, mode)
        if self.env.su:
            return domain
        rules = self.env['om.access.profile']._resolve(self.env.uid)
        grants_more = rules.grants_more(model_name, mode)
        if not rules.enabled or (domain == expression.FALSE_DOMAIN and not grants_more):
            return domain
        if not rules.allows(model_name, mode):
            return expression.FALSE_DOMAIN
        if grants_more:
            has_right = self.env['ir.model.access']._om_core_allows(model_name, mode)
            if not has_right:
                # only the profile gives the right: only on its records
                domain = expression.FALSE_DOMAIN
            domain = expression.OR([
                domain,
                self._om_granted_domain(model_name, mode, rules.grants(model_name, mode, has_right))])
        restricted = self.env[model_name]._om_profile_domain(rules, mode)
        return domain if restricted is None else expression.AND([domain or [], restricted])

    def _om_today(self):
        """ The date the access domains are computed for: filters on the date
        of creation (this week...) change with it. """
        return fields.Date.today()

    def _make_access_error(self, operation, records):
        # Say plainly that the profile refused, without naming the records:
        # the user may not be allowed to know them.
        rules = self.env['om.access.profile']._resolve(self.env.uid)
        if rules.enabled and records:
            model_label = self.env['ir.model']._get(records._name).name or records._name
            core = super()._compute_domain(records._name, operation)
            if core != expression.FALSE_DOMAIN and records.sudo().filtered_domain(core) == records.sudo():
                return AccessError(_(
                    "Your access profile does not allow you to %(operation)s these %(model)s "
                    "records: they are outside the ones allowed to you.\n\n"
                    "Ask your administrator if you need to.",
                    operation=_operation_label(self.env, operation), model=model_label))
        return super()._make_access_error(operation, records)

    def _om_core_domain(self, model_name, mode):
        """ The records Odoo's own record rules, without the profiles, leave to the user. """
        return super()._compute_domain(model_name, mode)

    def _om_core_allows(self, records, mode):
        """ Whether Odoo's own record rules, without the profiles, allow ``mode`` on ``records``. """
        domain = super()._compute_domain(records._name, mode)
        if domain == expression.FALSE_DOMAIN:
            return False
        records = records.sudo().with_context(active_test=False)
        return not domain or records.filtered_domain(domain) == records


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    def _om_profile_domain(self, rules, operation):
        """ The records the profiles of the current user leave to ``operation``,
        or None when they filter none. """
        or_groups, and_groups = rules.record_domains(self._name, operation)
        if not or_groups and not and_groups:
            return None

        eval_context = self.env['om.access.profile']._om_eval_context()

        def parse(terms):
            return expression.AND([expression.normalize_domain(safe_eval(term, eval_context)) for term in terms])

        extra = [parse(terms) for terms in and_groups]
        if or_groups:
            extra.append(expression.OR([parse(terms) for terms in or_groups]))
        restricted = expression.AND(extra)
        if operation == 'read' and (own := self._om_own_records_domain()):
            # a user always reads their own user and contact, and OdooBot's contact: Odoo reads them for its
            # own screens (the calendar, the preferences, the avatar, the OdooBot chat...), and they reveal
            # nothing the user does not know
            restricted = expression.OR([restricted, own])
        return restricted

    @api.model
    def _om_own_records_domain(self):
        if self._name == 'res.users':
            return [('id', '=', self.env.uid)]
        if self._name == 'res.partner':
            return [('id', 'in', self._om_always_readable_partner_ids())]
        return None

    @api.model
    def _om_always_readable_partner_ids(self):
        """ The contacts a user always reads: their own, and OdooBot's. Discuss opens a chat with OdooBot for
        every user on their first visit and reads its name as the user: refused, the chat is never made and
        Discuss fails on every page. OdooBot's name and avatar are no secret: every user sees them. """
        partner_ids = [self.env['res.users'].sudo().browse(self.env.uid).partner_id.id]
        odoobot = self.env.ref('base.partner_root', raise_if_not_found=False)
        if odoobot:
            partner_ids.append(odoobot.id)
        return partner_ids

    # Odoo 16 turns the attributes of a view into modifiers when it post-processes
    # it, then caches it: the rules apply before, to a view cached per user.
    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        rules = self.env['om.access.profile']._current_rules()
        if rules.enabled and rules.affects_views():
            self.env['om.access.profile']._apply_view_rules(rules, arch, self._name, view_type)
        return arch, view

    @api.model
    def _get_view_cache_key(self, view_id=None, view_type='form', **options):
        key = super()._get_view_cache_key(view_id, view_type, **options)
        rules = self.env['om.access.profile']._current_rules()
        if rules.enabled and rules.affects_views():
            key += ('om_access_manager', self.env.uid)
        return key

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        result = super().fields_get(allfields=allfields, attributes=attributes)
        rules = self.env['om.access.profile']._current_rules()
        if not rules.enabled:
            return result
        # The client offers Archive/Unarchive only when 'active' is writable,
        # so making it read-only removes the entries.
        if rules.model_flag(self._name, 'hide_archive'):
            for field_name in ARCHIVE_FIELDS:
                if field_name in result and 'readonly' in result[field_name]:
                    result[field_name]['readonly'] = True
        for field_name in rules.restricted_fields(self._name):
            if field_name in result and rules.field_mode(self._name, field_name) == 'readonly':
                if 'readonly' in result[field_name]:
                    result[field_name]['readonly'] = True
        return result

    def _om_archive_changes(self, vals):
        """ Whether vals archives or unarchives one of these records. A write repeating the current value,
        as CRM does with active=True when a lead is won, is not archiving. """
        for field_name in ARCHIVE_FIELDS & vals.keys():
            if field_name not in self._fields:
                return True
            if any(bool(record[field_name]) != bool(vals[field_name])
                   for record in self.sudo().with_context(active_test=False)):
                return True
        return False

    def write(self, vals):
        if self._name == 'hr.employee' and any(
                name.startswith('employee') for name in self.env['om.access.profile']._om_user_fields_in_filters()):
            # a filter reads the user's employee (user.employee_id.department_id...)
            self.env.registry.clear_caches()
        # Odoo does not enforce read-only on write, so fields_get() only hides
        # Archive/Unarchive; this is what refuses them.
        if not ARCHIVE_FIELDS.isdisjoint(vals) and self._om_archive_changes(vals):
            rules = self.env['om.access.profile']._current_rules()
            if rules.enabled and rules.model_flag(self._name, 'hide_archive'):
                raise UserError(_(
                    "Your access profile does not allow archiving '%s'.",
                    self.env['ir.model']._get(self._name).name or self._name))
        if self._om_changes_properties(vals):
            rules = self.env['om.access.profile']._current_rules()
            if rules.enabled and rules.has_flag('block_properties'):
                raise self.env['om.access.profile']._om_refusal(
                    _("Your access profile does not allow changing the properties of a form."),
                    model=self._name, record_ids=self.ids)
        if self._om_write_while_creating():
            return super(Base, self.sudo()).write(vals)
        return super().write(vals)

    @api.model
    def _create(self, data_list):
        records = super()._create(data_list)
        if not self.env.su:
            created = self.env.cr.cache.setdefault('om_access_created', {})
            created.setdefault((self.env.uid, self._name), set()).update(records._ids)
        return records

    def _om_write_while_creating(self):
        """ Whether the current user created ``self`` in this transaction and only the
        profile refuses to write it. create() writes the records it makes again:
        a variant writes its values on its template, inverse fields (cost,
        barcode...) are written once the record exists. A profile that allows
        create but not edit must let these writes through, or nothing can be
        created. Odoo's own rights still apply. """
        if self.env.su or not self._ids:
            return False
        created = self.env.cr.cache.get('om_access_created', {}).get((self.env.uid, self._name))
        if not created or not created.issuperset(self._ids):
            return False
        if self._om_has_access('write'):
            return False
        if self.env['ir.model.access']._om_core_allows(self._name, 'write'):
            return self.env['ir.rule']._om_core_allows(self, 'write')
        # the right to create given by a profile, on the records it may create
        rules = self.env['om.access.profile']._resolve(self.env.uid)
        return self._name in rules.granted_rights('create') and self._om_has_access('create')

    def _om_has_access(self, operation):
        try:
            self.check_access_rights(operation)
            self.check_access_rule(operation)
        except AccessError:
            return False
        return True

    def _om_changes_properties(self, vals):
        """ Whether ``vals`` changes the definition of properties: written on the
        definition itself, or carried by the values of a properties field. """
        for name, value in vals.items():
            field = self._fields.get(name)
            if field is None:
                continue
            if field.type == 'properties_definition':
                return True
            if field.type == 'properties' and isinstance(value, list) and any(
                    isinstance(item, dict) and (item.get('definition_changed') or item.get('definition_deleted'))
                    for item in value):
                return True
        return False

    def copy(self, default=None):
        # copy() goes through create(), so neither the button check nor
        # the record rules see it as a duplication.
        rules = self.env['om.access.profile']._current_rules()
        if rules.enabled and rules.model_flag(self._name, 'hide_duplicate'):
            raise UserError(_(
                "Your access profile does not allow duplicating '%s'.",
                self.env['ir.model']._get(self._name).name or self._name))
        return super().copy(default)

    @api.model
    def load(self, fields, data):
        # Every import lands here; import="0" on the view only hides the menu entry.
        rules = self.env['om.access.profile']._current_rules()
        if rules.enabled and rules.model_flag(self._name, 'hide_import'):
            raise UserError(_(
                "Your access profile does not allow importing '%s'.",
                self.env['ir.model']._get(self._name).name or self._name))
        return super().load(fields, data)

    def export_data(self, fields_to_export):
        rules = self.env['om.access.profile']._current_rules()
        if rules.enabled and rules.model_flag(self._name, 'hide_export'):
            raise UserError(_(
                "Your access profile does not allow exporting '%s'.",
                self.env['ir.model']._get(self._name).name or self._name))
        return super().export_data(fields_to_export)
