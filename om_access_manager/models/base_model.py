# _access_domain() is the one place where access can be subtracted per user in
# Odoo 20: ir.access permissions are OR-ed, so adding records never removes access.
# What a data rule opens beyond Odoo is added there too, before the profiles subtract.
from lxml import etree

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.tools.safe_eval import safe_eval

ARCHIVE_FIELDS = frozenset({'active', 'x_active'})


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    @api.ormcache('operation', 'self.env._access_context')
    def _access_domain(self, operation):
        # Not short circuited on self.env.su: the cache key lacks the superuser
        # flag, so a sudo result would be served to the same user without it.
        domain = super()._access_domain(operation)
        rules = self.env['om.access.profile']._resolve(self.env.uid)
        grants_more = rules.grants_more(self._name, operation)
        if not rules.enabled or (domain.is_false() and not grants_more):
            return domain
        if not rules.allows(self._name, operation):
            return Domain.FALSE
        if grants_more:
            has_right = self._om_core_right(operation)
            domain |= self._om_granted_domain(operation, rules.grants(self._name, operation, has_right))
        restricted = self._om_profile_domain(rules, operation)
        return domain if restricted is None else domain & restricted

    @api.model
    def _om_profile_domain(self, rules, operation):
        """ The records the profiles of the current user leave to ``operation``,
        or None when they filter none. """
        or_groups, and_groups = rules.record_domains(self._name, operation)
        if not or_groups and not and_groups:
            return None

        eval_context = self.env['om.access.profile']._om_eval_context()

        def parse(terms):
            return Domain.AND([Domain(safe_eval(term, eval_context)) for term in terms])

        extra = [parse(terms) for terms in and_groups]
        if or_groups:
            extra.append(Domain.OR([parse(terms) for terms in or_groups]))
        restricted = Domain.AND(extra)
        if operation == 'read' and (own := self._om_own_records_domain()):
            # a user always reads their own user and contact, and OdooBot's contact: Odoo reads them for its
            # own screens (the calendar, the preferences, the avatar, the OdooBot chat...), and they reveal
            # nothing the user does not know
            restricted |= own
        return restricted

    @api.model
    def _om_own_records_domain(self):
        if self._name == 'res.users':
            return Domain('id', '=', self.env.uid)
        if self._name == 'res.partner':
            return Domain('id', 'in', self._om_always_readable_partner_ids())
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

    def _make_access_error_message(self, operation, domain):
        # Say plainly that the profile refused, without naming the records:
        # the user may not be allowed to know them.
        rules = self.env['om.access.profile']._current_rules()
        if rules.enabled:
            model_label = self.env['ir.model']._get(self._name).name or self._name
            if not rules.allows(self._name, operation):
                return AccessError(_(
                    "Your access profile does not allow you to %(operation)s %(model)s.\n\n"
                    "Ask your administrator if you need to.",
                    operation=self._om_operation_label(operation), model=model_label))
            core = super()._access_domain(operation)
            if self and not core.is_false() and self.sudo().filtered_domain(core) == self.sudo():
                return AccessError(_(
                    "Your access profile does not allow you to %(operation)s these %(model)s "
                    "records: they are outside the ones allowed to you.\n\n"
                    "Ask your administrator if you need to.",
                    operation=self._om_operation_label(operation), model=model_label))
        return super()._make_access_error_message(operation, domain)

    def _om_operation_label(self, operation):
        return {
            'read': _("read"), 'write': _("edit"), 'create': _("create"), 'unlink': _("delete"),
        }.get(operation, operation)

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        result = super().get_view(view_id, view_type, **options)
        rules = self.env['om.access.profile']._current_rules()
        if not rules.enabled or not rules.affects_views():
            return result
        tree = etree.fromstring(result['arch'])
        self.env['om.access.profile']._apply_view_rules(rules, tree, self._name, view_type)
        result = dict(result, arch=etree.tostring(tree, encoding='unicode'))
        return result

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
            self.env.transaction.invalidate_ormcache('default')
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
        if self._om_created_here() and not self.has_access('write'):
            # create() writes the records it makes again: a variant writes its
            # values on its template, inverse fields (cost, barcode...) are
            # written once the record exists. A profile that allows create but
            # not edit lets these writes through, as long as Odoo's own rights do.
            core = super()._access_domain('write')
            records = self.sudo().with_context(active_test=False)
            if not core.is_false() and (core.is_true() or records.filtered_domain(core) == records):
                return super(Base, self.sudo()).write(vals)
            # the right to create given by a profile, on the records it may create
            rules = self.env['om.access.profile']._current_rules()
            if (self._name in rules.granted_rights('create') and not self._om_core_right('write')
                    and self.has_access('create')):
                return super(Base, self.sudo()).write(vals)
        return super().write(vals)

    @api.model
    def _create(self, data_list):
        records = super()._create(data_list)
        if not self.env.su:
            created = self.env.cr.cache.setdefault('om_access_created', {})
            created.setdefault((self.env.uid, self._name), set()).update(records._ids)
        return records

    def _om_created_here(self):
        """ Whether the current user created every record of ``self`` in this transaction. """
        if self.env.su or not self._ids:
            return False
        created = self.env.cr.cache.get('om_access_created', {}).get((self.env.uid, self._name))
        return bool(created) and created.issuperset(self._ids)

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
        # _access_domain() sees it as a duplication.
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


def core_domain(records, operation):
    """ The records Odoo itself, without the profiles, leaves to the user. """
    return super(Base, records)._access_domain(operation)
