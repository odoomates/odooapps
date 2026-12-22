# The Menus & Apps tab: the menu tree, and the panel of the clicked menu where
# every setting of its data is made. The panel writes the ordinary lines of the
# profile (model, menu, field, button, element lines, hidden reports and
# actions, allowed records), so the other tabs show the same rules.
import ast
import logging

from lxml import etree
from markupsafe import escape

from odoo import Command, _, api, models
from odoo.exceptions import AccessError, UserError

from .om_access_allowed import ALLOWED_KINDS
from .om_access_profile import BUTTON_XPATH, MODEL_FLAGS, PERM_FIELDS, UNGRANTABLE_GROUPS
from .om_access_profile_element import SETTINGS_MODEL, settings_app
from .om_access_profile_menu import RECORD_CHOICES
from .om_access_profile_model import DOMAIN_FIELDS, DRAFT_DOMAIN

_logger = logging.getLogger(__name__)

# the data a simple record filter does not offer to filter on: what only the system uses
SIMPLE_FILTER_SKIPPED = ('ir.', 'mail.', 'bus.', 'res.users.', 'base.', 'web_')


def _om_parse_simple_filter(domain):
    """ The rows of a record filter written as a simple one, or None.

    A simple filter is an OR of conditions, each 'field in these ids' or 'field
    is the user': [{'field': name, 'ids': [ids], 'me': bool}], one row a field.
    """
    text = (domain or '').strip()
    if not text:
        return []
    try:
        node = ast.parse(text, mode='eval').body
    except SyntaxError:
        return None
    if not isinstance(node, ast.List):
        return None
    leaves = [item for item in node.elts if not (isinstance(item, ast.Constant) and item.value == '|')]
    if len(node.elts) - len(leaves) != max(len(leaves) - 1, 0):
        return None
    rows = {}
    for leaf in leaves:
        if not (isinstance(leaf, (ast.Tuple, ast.List)) and len(leaf.elts) == 3):
            return None
        name, operator, value = leaf.elts
        if not (isinstance(name, ast.Constant) and isinstance(name.value, str)
                and isinstance(operator, ast.Constant) and operator.value in ('in', '=')):
            return None
        row = rows.setdefault(name.value, {'field': name.value, 'ids': [], 'me': False})
        if isinstance(value, ast.Name) and value.id == 'uid' and operator.value == '=':
            row['me'] = True
        elif isinstance(value, ast.List) and operator.value == 'in':
            for item in value.elts:
                if isinstance(item, ast.Name) and item.id == 'uid':
                    row['me'] = True
                elif isinstance(item, ast.Constant) and type(item.value) is int:
                    row['ids'].append(item.value)
                else:
                    return None
        else:
            return None
    return list(rows.values())


# the data most often limited along with what it belongs to, offered first
LINKED_FIRST = ('sale.order', 'account.move', 'purchase.order', 'crm.lead', 'project.task', 'stock.picking',
                'account.payment', 'hr.expense', 'helpdesk.ticket', 'mrp.production')


def _om_simple_filter_domain(rows, model, prefix=''):
    """ The record filter of these rows, False when they filter nothing; with ``prefix``, the filter of
    the data linked to them through that field (partner_id.category_id...). """
    terms = []
    for row in rows:
        field = model._fields.get(row.get('field'))
        # 'id': the records themselves (these projects), as the field to their own data
        is_self = row.get('field') == 'id'
        if field is None or not (is_self or field.type in ('many2one', 'many2many')):
            continue
        comodel = model._name if is_self else field.comodel_name
        path = prefix + field.name
        ids = sorted({int(record_id) for record_id in row.get('ids') or ()})
        if ids:
            terms.append('(%r, %r, %r)' % (path, 'in', ids))
        if row.get('me') and comodel == 'res.users':
            terms.append("(%r, 'in', [uid])" % path if field.type == 'many2many' and not prefix
                         else "(%r, '=', uid)" % path)
    if not terms:
        return False
    return '[%s]' % ', '.join(["'|'"] * (len(terms) - 1) + terms)

# the switches of some data, in the order of the panel
SWITCHES = (
    'hide_chatter', 'hide_send_message', 'hide_log_note', 'hide_followers', 'hide_attachments',
    'hide_activities', 'hide_export', 'hide_import', 'hide_archive', 'hide_duplicate', 'hide_print',
    'hide_action_menu',
)
FIELD_MODES = ('keep', 'readonly', 'hide', 'required')
# the module that brings the data an allowed record kind filters: the kind is
# offered on the app made by that module
KIND_MODULES = {
    'journal': ('account',), 'pos': ('point_of_sale',), 'warehouse': ('stock',),
    'location': ('stock',), 'team': ('sales_team', 'sale', 'crm'), 'dashboard': ('spreadsheet_dashboard',),
}
ACTION_TYPES = {
    'ir.actions.server': 'hidden_action_ids',
    'ir.actions.act_window': 'hidden_window_action_ids',
}
LEVEL_RIGHTS = {
    'full': (True, True, True, True),
    'user': (True, True, True, True),
    'readonly': (True, False, False, False),
    'none': (False, False, False, False),
}


def _om_inherited_values(from_menus):
    """ The values of a model line holding what the menus above give: rights,
    switches and record filters (several filters are joined: a + b is their
    AND once evaluated). """
    rights, by_operation, flags, _menus = from_menus
    values = {**dict(zip(PERM_FIELDS, rights)), **{flag: flag in flags for flag in MODEL_FLAGS}}
    terms = [by_operation.get(operation, ()) for operation in ('read', 'write', 'create', 'unlink')]
    common = [term for term in terms[0] if all(term in other for other in terms[1:])]
    values['domain'] = ' + '.join(common) or False
    for operation, field_name in (('write', 'domain_write'), ('unlink', 'domain_unlink'),
                                  ('read', 'domain_read'), ('create', 'domain_create')):
        extra = [term for term in by_operation.get(operation, ()) if term not in common]
        values[field_name] = ' + '.join(extra) or False
    return values


def _om_write_changes(line, values):
    """ Write only what changes: the history of the profile names those fields. """
    changed = {name: value for name, value in values.items() if (line[name] or False) != (value or False)}
    if changed:
        line.write(changed)


class OmAccessProfile(models.Model):
    _inherit = 'om.access.profile'

    @api.model
    def _om_check_admin(self):
        if not self.env.user.has_group('om_access_manager.group_access_manager'):
            raise AccessError(_("Only the administrators can edit access profiles."))

    #
    # the tree
    #

    @api.model
    def om_menu_tree(self):
        """ Every menu, for the menu tree, with the data it opens. Read with sudo:
        a menu the administrator cannot see may still need hiding. """
        self._om_check_admin()
        menus = self.env['ir.ui.menu'].sudo().with_context(**{'ir.ui.menu.full_list': True}).search([])
        # the Access Manager app is for the access managers: never hidden or restricted from here
        app = self.env.ref('om_access_manager.om_access_root_menu', raise_if_not_found=False)
        if app:
            menus = menus.filtered(lambda menu: not menu.parent_path.startswith(f'{app.id}/'))
        Wizard = self.env['om.access.app.wizard']
        models_of, roots = {}, {}
        for menu in menus:
            model_name = menu.action and Wizard._menu_model(menu)
            if model_name:
                models_of[menu.id] = model_name
                roots.setdefault(model_name, set()).add(int(menu.parent_path.split('/')[0]))
        labels = {model.model: model.name for model in self.env['ir.model'].sudo().search(
            [('model', 'in', list(roots))])}
        return [{
            'id': menu.id,
            'name': menu.name,
            'parent_id': menu.parent_id.id,
            'model': models_of.get(menu.id) or False,
            'model_label': labels.get(models_of.get(menu.id)) or False,
            'shared': len(roots.get(models_of.get(menu.id), ())) > 1,
            # a wizard (the Settings) holds no data to make read only
            'can_read_only': bool(menu.child_id) or bool(
                models_of.get(menu.id) and not self.env[models_of[menu.id]]._transient),
        } for menu in menus]

    @api.model
    def om_tree_prints(self):
        """ {model: [report or Action menu entry, ...]} for the data the menus
        open: the rows under each menu of the tree. """
        self._om_check_admin()
        Wizard = self.env['om.access.app.wizard']
        model_names = {
            model_name for menu in self.env['ir.ui.menu'].sudo().with_context(**{'ir.ui.menu.full_list': True}).search([('action', '!=', False)])
            if (model_name := Wizard._menu_model(menu))
        }
        result = {}
        for report in self.env['ir.actions.report'].sudo().search([('model', 'in', list(model_names))]):
            result.setdefault(report.model, []).append({
                'type': report._name, 'id': report.id, 'label': report.name, 'kind': 'report'})
        for action_model in ACTION_TYPES:
            actions = self.env[action_model].sudo().search([('binding_model_id.model', 'in', list(model_names))])
            for action in actions:
                result.setdefault(action.binding_model_id.model, []).append({
                    'type': action_model, 'id': action.id, 'label': action.name, 'kind': 'action'})
        for entries in result.values():
            entries.sort(key=lambda entry: (entry['kind'] != 'report', (entry['label'] or '').lower()))
            self._om_name_report_twins(entries)
        return result

    def _om_name_report_twins(self, entries):
        """ Two reports of the same name (a quotation and its variant): each says which. """
        labels = [entry['label'] for entry in entries]
        for entry in entries:
            if entry['type'] == 'ir.actions.report' and labels.count(entry['label']) > 1:
                report = self.env['ir.actions.report'].sudo().browse(entry['id'])
                entry['label'] = f"{entry['label']} ({report.report_name})"

    def om_toggle_print(self, action_type, action_id, hidden):
        """ Hide or show a report or an Action menu entry, from its row of the tree. """
        self._om_check_admin()
        self.ensure_one()
        self._om_set_print(None, None, {'type': action_type, 'id': action_id, 'hidden': hidden})
        return True

    def om_tree_state(self):
        """ What the profile restricts, for the marks of the tree: the menu
        rules, and per data what is set on it. """
        self._om_check_admin()
        if not self:
            return {'menu_rules': {}, 'models': {}, 'apps': {}, 'hidden_prints': []}
        self.ensure_one()
        profile = self.sudo()
        menu_rules = {
            line.menu_id.id: self._om_rule_values(line) for line in profile.menu_rule_ids
        }
        inherited = profile.menu_rule_ids._om_rights_by_model()
        state = {}

        def entry(model_name):
            return state.setdefault(model_name, {
                'rights': [True] * 4, 'source': False, 'records': 'all', 'grants_more': False,
                'fields': 0, 'buttons': 0, 'elements': 0, 'print': 0, 'switches': 0})

        for model_name, (rights, by_operation, flags, _menus) in inherited.items():
            item = entry(model_name)
            item.update(rights=list(rights), source='menu', records='filter' if by_operation else 'all',
                        switches=len(flags))
        for line in profile.model_ids:
            item = entry(line.model_id.model)
            item.update(rights=[line[name] for name in PERM_FIELDS], source='data',
                        records=self._om_records_choice(line)[0], grants_more=line.grants_more,
                        switches=sum(1 for flag in MODEL_FLAGS if line[flag]))
        for line in profile.field_ids:
            if line.mode != 'keep' or line.no_export:
                entry(line.model_id.model)['fields'] += 1
        for line in profile.button_ids:
            entry(line.model_id.model)['buttons'] += 1
        for line in profile.element_ids:
            entry(line.model_id.model)['elements'] += 1
        for report in profile.hidden_report_ids:
            entry(report.model)['print'] += 1
        for action in profile.hidden_action_ids:
            if action.binding_model_id:
                entry(action.binding_model_id.model)['print'] += 1
        for action in profile.hidden_window_action_ids:
            if action.binding_model_id:
                entry(action.binding_model_id.model)['print'] += 1
        # the apps holding allowed records
        apps = {}
        Menu = self.env['ir.ui.menu'].sudo().with_context(**{'ir.ui.menu.full_list': True})
        for root in Menu.search([('parent_id', '=', False)]):
            count = sum(len(kind['records']) + kind['per_user'] for kind in profile._om_app_allowed(root))
            if count:
                apps[root.id] = count
        hidden_prints = [f'{record._name},{record.id}' for record in (
            *profile.hidden_report_ids, *profile.hidden_action_ids, *profile.hidden_window_action_ids)]
        # the apps this profile opens through a granted group
        granted_apps = [root.id for root in Menu.search([('parent_id', '=', False)])
                        if profile.granted_group_ids & self.env['ir.ui.menu'].sudo().with_context(**{'ir.ui.menu.full_list': True}).search(
                            [('id', 'child_of', root.id)]).groups_id]
        return {'menu_rules': menu_rules, 'models': state, 'apps': apps, 'hidden_prints': hidden_prints,
                'granted_apps': granted_apps}

    def om_app_access(self, user_ids):
        """ Per app (top menu) opened by groups: whether the users of the
        profile can all open it, and what ticking it grants. ``user_ids`` are
        the users on the form, saved or not. """
        self._om_check_admin()
        profile = self.sudo()[:1]
        members = self.env['res.users'].sudo().browse(user_ids).exists()
        if profile:
            members |= profile.group_ids.users | profile.assignment_ids.filtered(
                lambda line: line.state == 'active').user_id
        exempt = self.env['om.access.profile']._exempt_user_ids()
        members = members.filtered(lambda user: user.active and not user.share and user.id not in exempt)
        result = {}
        Menu = self.env['ir.ui.menu'].sudo().with_context(**{'ir.ui.menu.full_list': True})
        for root in Menu.search([('parent_id', '=', False)]):
            gates = root.groups_id
            if not gates:
                continue
            levels = (profile or self.env['om.access.profile'].sudo().new({}))._om_app_grants(root)
            # the access level of the app itself (Purchase), its lowest group first
            own = next((level for level in levels
                        if gates.category_id.filtered(lambda p: p.id == level['privilege_id'])), None)
            if not own:
                continue
            result[root.id] = {
                'gate_ids': gates.ids,
                'grant': {'id': own['groups'][0]['id'],
                          'name': self.env['res.groups'].sudo().browse(own['groups'][0]['id']).display_name},
                'group_ids': [group['id'] for level in levels for group in level['groups']],
                'open': all(user.groups_id & gates for user in members),
                'missing': [{'id': user.id, 'name': user.name}
                            for user in members if not user.groups_id & gates],
            }
        return result

    def om_give_app_to_users(self, menu_id, user_ids):
        """ Give an app to the users of the profile who cannot open it, on their own form:
        they keep it without the profile. The other way is Grants Them, on the profile. """
        self._om_check_admin()
        self.ensure_one()
        access = self.om_app_access(user_ids).get(menu_id)
        if not access:
            raise UserError(_("Unknown access level."))
        users = self.env['res.users'].sudo().browse([user['id'] for user in access['missing']])
        if users:
            users.write({'groups_id': [Command.link(access['grant']['id'])]})
            self.message_post(
                body=_("%(group)s added on the user form of: %(users)s",
                       group=escape(access['grant']['name']), users=escape(', '.join(users.mapped('name')))),
                subtype_xmlid='mail.mt_note')

    #
    # reading
    #

    @api.model
    def _om_rule_values(self, line):
        values = {name: line[name] for name in PERM_FIELDS + MODEL_FLAGS}
        values.update(records=line.records, edit_draft_only=line.edit_draft_only,
                      include_shared=line.include_shared)
        return values

    @api.model
    def _om_records_choice(self, line):
        """ (choice, edit drafts only) read back from the filters of a model line;
        'custom' for a filter written by hand. """
        presets = self.env['om.access.profile.model']._preset_domains(line.model_id.model)
        domain = (line.domain or '').strip()
        drafts = (line.domain_write or '').strip() == DRAFT_DOMAIN
        others = any((line[name] or '').strip() for name in DOMAIN_FIELDS[1:]
                     if not (drafts and name in ('domain_write', 'domain_unlink')))
        if others:
            return 'custom', drafts
        if not domain:
            return 'all', drafts
        for key, (field_name, preset) in presets.items():
            if field_name == 'domain' and preset == domain:
                return key, drafts
        return 'custom', drafts

    @api.model
    def _om_record_choices(self, model_name):
        presets = self.env['om.access.profile.model']._preset_domains(model_name)
        labels = dict(RECORD_CHOICES)
        return [('all', labels['all'])] + [
            (key, labels[key]) for key, _label in RECORD_CHOICES[1:] if key in presets]

    @api.model
    def _om_view_archs(self, menu, model_name):
        """ [(view type, arch)] of the views the menu opens: the action's own,
        else the default ones. """
        action = menu.sudo().action
        own = {}
        if action and action._name == 'ir.actions.act_window':
            own = {view_type: view_id for view_id, view_type in action.views if view_id}
        model = self.env[model_name].sudo()
        archs = []
        for view_type in ('tree', 'form', 'kanban', 'search'):
            try:
                arch = model.get_view(own.get(view_type), view_type=view_type)['arch']
            except Exception:  # noqa: BLE001 - the model may have no such view
                _logger.debug("no %s view for %s", view_type, model_name, exc_info=True)
                continue
            archs.append((view_type, etree.fromstring(arch)))
        return archs

    @staticmethod
    def _om_top_level(node):
        """ Not inside the nested view of an x2many. """
        return not any(ancestor.tag == 'field' for ancestor in node.iterancestors())

    def _om_panel_fields(self, archs, model_name):
        model = self.env[model_name]
        lines = {line.field_id.name: line for line in self.field_ids if line.model_id.model == model_name}
        found = {}
        for view_type, root in archs:
            if view_type == 'search':
                continue
            for node in root.iter('field'):
                name = node.get('name')
                field = model._fields.get(name)
                if (field is None or name in found or not self._om_top_level(node)
                        or node.get('invisible') in ('1', 'True') or node.get('column_invisible') in ('1', 'True')):
                    continue
                found[name] = {
                    'name': name,
                    'label': node.get('string') or field._description_string(self.env),
                    'type': field.type,
                    'mode': lines[name].mode if name in lines else 'keep',
                    'condition': lines[name].condition or '' if name in lines else '',
                    'no_export': bool(name in lines and lines[name].no_export),
                }
        # the rules on fields of other screens of the data
        for name, line in lines.items():
            if name not in found and name in model._fields:
                found[name] = {'name': name, 'label': line.field_id.field_description, 'type': model._fields[name].type,
                               'mode': line.mode, 'condition': line.condition or '', 'no_export': line.no_export}
        return list(found.values())

    def _om_panel_buttons(self, archs, model_name):
        Scan = self.env['om.access.scan.buttons']
        lines = {}
        for line in self.button_ids.filtered(lambda line: line.model_id.model == model_name):
            lines.setdefault((line.button_type, line.button_name), line)
        found = {}
        # where each button is and how it looks, to draw it as on the screen: in the form
        # header, a smart button, or elsewhere; a main (highlighted) button
        looks = {}
        # the menu's own views first, then the other screens of the data: a menu
        # opening a server action shows a view chosen in code
        for view_type, root in archs + [arch for arch in Scan._view_archs(model_name) if arch[0] != 'search']:
            for node in root.xpath(BUTTON_XPATH):
                button_type = node.get('type') or 'object'
                key = (button_type, node.get('name'))
                if button_type not in ('object', 'action') or key in found or not self._om_top_level(node):
                    continue
                found[key] = Scan._label(node, button_type, key[1])
                css = (node.get('class') or '').split()
                place = ('stat' if 'oe_stat_button' in css
                         else 'header' if any(ancestor.tag == 'header' for ancestor in node.iterancestors())
                         else 'other')
                looks[key] = {'place': place, 'primary': bool({'oe_highlight', 'btn-primary'} & set(css)),
                              'icon': node.get('icon') or ''}
        for key, line in lines.items():
            found.setdefault(key, line.button_label or line.button_name)
        return [{
            'button_type': button_type, 'button_name': name, 'label': label,
            'mode': lines[(button_type, name)].mode if (button_type, name) in lines else 'visible',
            'condition': lines[(button_type, name)].condition or '' if (button_type, name) in lines else '',
            **looks.get((button_type, name), {'place': 'other', 'primary': False, 'icon': ''}),
        } for (button_type, name), label in found.items()]

    def _om_panel_elements(self, menu, archs, model_name):
        hidden = {(line.element_type, line.element_name or ''): line
                  for line in self.element_ids if line.model_id.model == model_name}
        found = {}
        for view_type, root in archs:
            if view_type == 'form':
                nodes = [('page', node) for node in root.iter('page')]
                if model_name == SETTINGS_MODEL:
                    nodes += [('settings', node) for node in root.iter('div') if settings_app(node)]
            elif view_type == 'search':
                nodes = [('filter', node) for node in root.iter('filter')]
            else:
                continue
            for element_type, node in nodes:
                name = (settings_app(node) if element_type == 'settings' else node.get('name')) or ''
                if not name or (element_type, name) in found or not self._om_top_level(node):
                    continue
                label = node.get('string') or name
                if element_type == 'filter' and 'group_by' in (node.get('context') or ''):
                    label = _("%s (group by)", label)
                found[(element_type, name)] = label
        action = menu.sudo().action
        if action and action._name == 'ir.actions.act_window':
            labels = dict(self.env['ir.actions.act_window.view']._fields['view_mode']._description_selection(
                self.env))
            for view_type in (action.view_mode or '').split(','):
                view_type = view_type.strip()
                if view_type and view_type != 'form':
                    found[('view', view_type)] = labels.get(view_type, view_type)
        for (element_type, name), line in hidden.items():
            found.setdefault((element_type, name), line.element_label or name)
        return [{
            'element_type': element_type, 'element_name': name, 'label': label,
            'hidden': (element_type, name) in hidden,
            'condition': hidden[(element_type, name)].condition or '' if (element_type, name) in hidden else '',
        } for (element_type, name), label in found.items()]

    def _om_panel_print(self, model_name):
        reports = self.env['ir.actions.report'].sudo().search([('model', '=', model_name)])
        entries = [{'type': 'ir.actions.report', 'id': report.id, 'label': report.name,
                    'kind': _("Print"), 'hidden': report in self.hidden_report_ids} for report in reports]
        for action_model, field_name in ACTION_TYPES.items():
            for action in self.env[action_model].sudo().search([('binding_model_id.model', '=', model_name)]):
                entries.append({'type': action_model, 'id': action.id, 'label': action.name,
                                'kind': _("Action"), 'hidden': action in self[field_name]})
        self._om_name_report_twins(entries)
        return entries

    def _om_also_opened_by(self, menu, model_name):
        Wizard = self.env['om.access.app.wizard']
        menus = self.env['ir.ui.menu'].sudo().with_context(**{'ir.ui.menu.full_list': True}).search([('action', '!=', False), ('id', '!=', menu.id)])
        return [other.complete_name for other in menus if Wizard._menu_model(other) == model_name]

    def _om_app_allowed(self, menu):
        """ The allowed record kinds that belong to the app of ``menu``. """
        xmlid = menu.sudo().get_external_id().get(menu.id, '')
        module = xmlid.split('.')[0] if xmlid else ''
        kinds = [kind for kind, modules in KIND_MODULES.items()
                 if module in modules and kind in ALLOWED_KINDS and ALLOWED_KINDS[kind][1] in self.env]
        result = []
        for kind in kinds:
            label, model_name, _filters = ALLOWED_KINDS[kind]
            lines = self.allowed_ids.filtered(lambda line: line.kind == kind)
            result.append({
                'kind': kind, 'label': str(label), 'model': model_name,
                'per_user': any(lines.mapped('per_user')),
                'records': [{'line_id': line.id, 'id': line.res_id, 'name': line.display_name}
                            for line in lines if not line.per_user],
            })
        return result

    def _om_app_grants(self, menu):
        """ The groups that open the app of ``menu``, by application (Purchase:
        User, Administrator), and which one this profile grants. """
        menus = self.env['ir.ui.menu'].sudo().with_context(**{'ir.ui.menu.full_list': True}).search([('id', 'child_of', menu.id)])
        gates = menus.groups_id
        # Odoo 16 has no access levels: the application of the groups stands in
        privileges = gates.category_id
        forbidden = self.env['res.groups']
        for xmlid in UNGRANTABLE_GROUPS:
            forbidden |= self.env.ref(xmlid, raise_if_not_found=False) or self.env['res.groups']
        result = []
        for privilege in privileges.sorted(lambda p: (p.sequence, p.name)):
            groups = self.env['res.groups'].sudo().search([('category_id', '=', privilege.id)]).filtered(
                lambda group: not ((group | group.trans_implied_ids) & forbidden))
            if not groups:
                continue
            # the lower levels first: a group implying another of the app comes after it
            groups = groups.sorted(lambda group: (len(group.trans_implied_ids & groups), group.id))
            granted = groups & self.granted_group_ids
            result.append({
                'privilege_id': privilege.id, 'name': privilege.name,
                'groups': [{'id': group.id, 'name': group.name} for group in groups],
                'granted': granted[:1].id or False,
            })
        return result

    def om_menu_panel(self, menu_id):
        """ Everything the panel shows for one menu of this profile. """
        self._om_check_admin()
        self.ensure_one()
        profile = self.sudo()
        menu = self.env['ir.ui.menu'].sudo().with_context(**{'ir.ui.menu.full_list': True}).browse(menu_id).exists()
        if not menu:
            raise UserError(_("This menu no longer exists."))
        model_name = menu.action and self.env['om.access.app.wizard']._menu_model(menu)
        rules = {line.menu_id.id: line for line in profile.menu_rule_ids}
        ancestors = [int(part) for part in menu.parent_path.split('/') if part][:-1][::-1]
        inherited = next((rules[menu_id] for menu_id in ancestors if menu_id in rules), None)
        data = {
            'menu': {'id': menu.id, 'name': menu.name, 'path': menu.complete_name,
                     'depth': len(ancestors), 'has_children': bool(menu.child_id)},
            'hidden': bool(set(profile.hidden_menu_ids._ids) & {menu.id, *ancestors}),
            'rule': self._om_rule_values(rules[menu.id]) if menu.id in rules else False,
            'inherited': inherited and dict(self._om_rule_values(inherited),
                                            menu=inherited.menu_id.complete_name),
            'switch_labels': {flag: self.env['om.access.profile.model']._fields[flag].string for flag in SWITCHES},
            'record_labels': dict(RECORD_CHOICES),
            'model': False,
        }
        if not menu.parent_id:
            data['allowed'] = profile._om_app_allowed(menu)
            data['grants'] = profile._om_app_grants(menu)
        if menu.child_id:
            data['level'] = profile._om_current_level(menu, rules.get(menu.id))
        if model_name:
            line = profile.model_ids.filtered(lambda line: line.model_id.model == model_name)[:1]
            from_menus = profile.menu_rule_ids._om_rights_by_model().get(model_name)
            if line:
                records, drafts = self._om_records_choice(line)
                rights = dict({name: line[name] for name in PERM_FIELDS + MODEL_FLAGS},
                              records=records, edit_draft_only=drafts)
                source = 'data'
            elif from_menus:
                rights_tuple, by_operation, flags, _menus = from_menus
                rights = dict(dict(zip(PERM_FIELDS, rights_tuple)), **{flag: flag in flags for flag in MODEL_FLAGS},
                              records='filter' if by_operation else 'all', edit_draft_only=False)
                source = 'menu'
            else:
                rights = dict(dict.fromkeys(PERM_FIELDS, True), **dict.fromkeys(MODEL_FLAGS, False),
                              records='all', edit_draft_only=False)
                source = False
            archs = self._om_view_archs(menu, model_name)
            simple = _om_parse_simple_filter(line.domain) if line and rights['records'] == 'custom' else None
            # Edit drafts only goes with it; another per operation filter does not
            others = [name for name in DOMAIN_FIELDS[1:]
                      if not (rights['edit_draft_only'] and name in ('domain_write', 'domain_unlink'))]
            if simple and not any((line[name] or '').strip() for name in others):
                rights['records'] = 'some'
            else:
                simple = None
            data.update({
                'model': model_name,
                'model_label': self.env['ir.model']._get(model_name).name,
                'also': self._om_also_opened_by(menu, model_name),
                'rights': rights,
                'source': source,
                'line_id': line.id or False,
                'grants_more': line.grants_more,
                'record_choices': self._om_record_choices(model_name),
                'drafts_possible': 'draft' in self.env['om.access.profile.model']._preset_domains(model_name),
                'fields': profile._om_panel_fields(archs, model_name),
                'simple_filter': profile._om_simple_filter_values(simple or [], model_name),
                'linked': profile._om_linked_suggestions(simple or [], model_name),
                'filter_fields': profile._om_filter_fields(archs, model_name),
                'buttons': profile._om_panel_buttons(archs, model_name),
                'elements': profile._om_panel_elements(menu, archs, model_name),
                'print': profile._om_panel_print(model_name),
                # only Settings users open the Settings
                'apply_to_admin': profile.apply_to_admin,
            })
        return data

    def _om_filter_fields(self, archs, model_name):
        """ The fields a simple record filter offers: the links to other data, those on the screens
        of the menu first. """
        model = self.env[model_name]
        shown = [node.get('name') for _view_type, root in archs for node in root.iter('field')]
        fields = []
        for name, field in model._fields.items():
            if (field.type not in ('many2one', 'many2many') or not (field.store or field.search)
                    or not field.comodel_name or field.comodel_name.startswith(SIMPLE_FILTER_SKIPPED)
                    or name in ('create_uid', 'write_uid') or field.comodel_name not in self.env):
                continue
            fields.append({
                'name': name,
                'label': field._description_string(self.env),
                'model': field.comodel_name,
                'is_user': field.comodel_name == 'res.users',
                'shown': name in shown,
                # a many2many is filtered through its table, indexed by Odoo; a many2one needs its own index
                'indexed': field.type == 'many2many' or bool(field.index),
            })
        fields.sort(key=lambda field: (not field['shown'], field['label'].lower()))
        # the records themselves first: only these projects, these teams
        fields.insert(0, {
            'name': 'id', 'label': self.env['ir.model']._get(model_name).name, 'model': model_name,
            'is_user': model_name == 'res.users', 'shown': True, 'indexed': True,
        })
        return fields

    def _om_simple_filter_values(self, rows, model_name):
        """ The rows of a simple filter, with the names of their records. """
        model = self.env[model_name]
        result = []
        for row in rows:
            field = model._fields.get(row['field'])
            comodel = model_name if row['field'] == 'id' else field is not None and field.comodel_name
            if field is None or not comodel:
                continue
            records = self.env[comodel].sudo().browse(row['ids']).exists()
            result.append({
                'field': field.name, 'model': comodel, 'me': row['me'],
                'records': [{'id': record.id, 'name': record.display_name} for record in records],
            })
        return result

    def _om_linked_suggestions(self, rows, model_name):
        """ The data linked to the records a simple filter keeps (the sales orders of these customers),
        offered to be limited the same way in one click. """
        if not rows:
            return []
        model = self.env[model_name]
        links = self.env['ir.model.fields'].sudo().search([
            ('ttype', '=', 'many2one'), ('relation', '=', model_name), ('store', '=', True),
            ('model_id.transient', '=', False), ('model', '!=', model_name)])
        lines = {line.model_id.model: line for line in self.model_ids}
        result = []
        for link in links:
            if (link.model not in self.env or link.model.startswith(SIMPLE_FILTER_SKIPPED)
                    or self.env[link.model]._abstract or link.name in ('create_uid', 'write_uid')):
                continue
            domain = _om_simple_filter_domain(rows, model, prefix=link.name + '.')
            line = lines.get(link.model)
            current = (line.domain or '').strip() if line else ''
            result.append({
                'model': link.model,
                'field': link.name,
                'label': '%s (%s)' % (self.env['ir.model']._get(link.model).name, link.field_description),
                'applied': current == domain,
                'own_filter': bool(current) and current != domain,
            })
        result.sort(key=lambda item: (item['model'] not in LINKED_FIRST,
                                      LINKED_FIRST.index(item['model']) if item['model'] in LINKED_FIRST else 0,
                                      not item['applied'], item['field'] != 'partner_id', item['label'].lower()))
        # one link a data, the one in use or else the main one (the customer, not the delivery address)
        seen, kept = set(), []
        for item in result:
            if item['model'] not in seen:
                seen.add(item['model'])
                kept.append(item)
        return kept[:8]

    def _om_set_data_linked(self, menu, model_name, change):
        """ Limit the data linked to the records of the simple filter of this data, the same way. """
        line = self._om_model_line(model_name, create=False)
        rows = _om_parse_simple_filter(line.domain) if line else None
        target, field_name = change.get('model'), change.get('field')
        if not rows or target not in self.env or field_name not in self.env[target]._fields:
            raise UserError(_("Set the records to keep first."))
        field = self.env[target]._fields[field_name]
        if field.type != 'many2one' or field.comodel_name != model_name:
            raise UserError(_("This data is not linked to %s.", model_name))
        domain = _om_simple_filter_domain(rows, self.env[model_name], prefix=field_name + '.')
        target_line = self._om_model_line(target)
        if change.get('remove'):
            if (target_line.domain or '').strip() == domain:
                _om_write_changes(target_line, {'domain': False})
        else:
            _om_write_changes(target_line, {'domain': domain})
        self._om_drop_if_empty(target_line)

    def _om_set_data_filter(self, menu, model_name, change):
        """ The simple record filter of the data: its rows, in place of the record filter. """
        if not model_name:
            raise UserError(_("This menu opens no data."))
        domain = _om_simple_filter_domain(change.get('rows') or [], self.env[model_name])
        self._om_set_data_line(menu, model_name, {})
        line = self._om_model_line(model_name)
        _om_write_changes(line, {'domain': domain})
        self._om_drop_if_empty(line)

    def _om_current_level(self, menu, rule):
        """ The access level a menu with children is at, if it matches one. """
        hidden = self.hidden_menu_ids
        if menu in hidden:
            return 'none'
        rights = tuple(rule[name] for name in PERM_FIELDS) if rule else LEVEL_RIGHTS['full']
        config = self._om_config_menus(menu)
        if rights == LEVEL_RIGHTS['readonly'] and not (config & hidden):
            return 'readonly'
        if rights == LEVEL_RIGHTS['full'] and not rule:
            if config and config <= hidden:
                return 'user'
            if not (config & hidden):
                return 'full'
        return False

    #
    # writing
    #

    def om_menu_panel_set(self, menu_id, change):
        """ Apply one change made in the panel; return the panel again. """
        self._om_check_admin()
        self.ensure_one()
        menu = self.env['ir.ui.menu'].sudo().with_context(**{'ir.ui.menu.full_list': True}).browse(menu_id).exists()
        if not menu:
            raise UserError(_("This menu no longer exists."))
        model_name = menu.action and self.env['om.access.app.wizard']._menu_model(menu)
        kind = change.get('kind')
        handler = getattr(self, f'_om_set_{kind}', None) if kind in (
            'data_rights', 'data_reset', 'data_line', 'data_filter', 'data_linked', 'grant', 'menu_rights', 'menu_reset', 'level', 'field', 'button',
            'element', 'print', 'allowed', 'hide_menu') else None
        if handler is None:
            raise UserError(_("Unknown change: %s", kind))
        handler(menu, model_name, change)
        return self.om_menu_panel(menu_id)

    def _om_model_line(self, model_name, create=True):
        line = self.model_ids.filtered(lambda line: line.model_id.model == model_name)[:1]
        if not line and create:
            line = self.env['om.access.profile.model'].create({
                'profile_id': self.id, 'model_id': self.env['ir.model']._get(model_name).id})
        return line

    def _om_set_data_rights(self, menu, model_name, change):
        if not model_name:
            raise UserError(_("This menu opens no data."))
        values = {name: bool(change[name]) for name in PERM_FIELDS + MODEL_FLAGS if name in change}
        line = self._om_model_line(model_name, create=False)
        from_menus = self.menu_rule_ids._om_rights_by_model().get(model_name)
        if not line and from_menus:
            # start from what the menus above give, so changing one box keeps the others
            values = {**_om_inherited_values(from_menus), **values}
        records = change.get('records')
        presets = self.env['om.access.profile.model']._preset_domains(model_name)
        if records == 'all':
            values['domain'] = False
        elif records in presets and presets[records][0] == 'domain':
            values['domain'] = presets[records][1]
        if 'edit_draft_only' in change and 'draft' in presets:
            drafts = DRAFT_DOMAIN if change['edit_draft_only'] else False
            values.update(domain_write=drafts, domain_unlink=drafts)
        if line:
            _om_write_changes(line, values)
            self._om_drop_if_empty(line)
        elif from_menus or not (all(values.get(name, True) for name in PERM_FIELDS)
                                and not any(values.get(name) for name in MODEL_FLAGS + DOMAIN_FIELDS)):
            self.env['om.access.profile.model'].create(dict(
                values, profile_id=self.id, model_id=self.env['ir.model']._get(model_name).id))

    def _om_drop_if_empty(self, line):
        """ No line means full access: one back to everything allowed goes. """
        if (line and not line.grants_more and all(line[name] for name in PERM_FIELDS)
                and not any(line[name] for name in MODEL_FLAGS)
                and not any((line[name] or '').strip() for name in DOMAIN_FIELDS)
                and not self.menu_rule_ids._om_rights_by_model().get(line.model_id.model)):
            line.unlink()

    def _om_set_data_line(self, menu, model_name, change):
        """ A rule on the data, kept even at full access: the filters are about
        to be written in the rule form. """
        if not model_name:
            raise UserError(_("This menu opens no data."))
        if not self._om_model_line(model_name, create=False):
            from_menus = self.menu_rule_ids._om_rights_by_model().get(model_name)
            line = self._om_model_line(model_name)
            if from_menus:
                line.write(_om_inherited_values(from_menus))

    def _om_set_grant(self, menu, model_name, change):
        """ Grant one group of an application (Purchase / User), or none of them. """
        privilege = self.env['ir.module.category'].sudo().browse(change.get('privilege_id')).exists()
        if not privilege:
            raise UserError(_("Unknown access level."))
        of_privilege = self.env['res.groups'].sudo().search([('category_id', '=', privilege.id)])
        granted = self.granted_group_ids - of_privilege
        if change.get('group_id'):
            group = of_privilege.filtered(lambda group: group.id == change['group_id'])
            if not group:
                raise UserError(_("This group does not open this app."))
            granted |= group
        self.granted_group_ids = granted

    def _om_set_data_reset(self, menu, model_name, change):
        self._om_model_line(model_name, create=False).unlink()

    def _om_set_menu_rights(self, menu, model_name, change):
        Rule = self.env['om.access.profile.menu']
        rule = self.menu_rule_ids.filtered(lambda line: line.menu_id == menu)
        values = {name: change[name] for name in PERM_FIELDS + MODEL_FLAGS
                  + ('records', 'edit_draft_only', 'include_shared') if name in change}
        if rule:
            _om_write_changes(rule, values)
        else:
            inherited = self._om_inherited_rule(menu)
            base = self._om_rule_values(inherited) if inherited else {}
            Rule.create(dict(base, **values, profile_id=self.id, menu_id=menu.id))

    def _om_inherited_rule(self, menu):
        rules = {line.menu_id.id: line for line in self.menu_rule_ids}
        ancestors = [int(part) for part in menu.parent_path.split('/') if part][:-1][::-1]
        return next((rules[menu_id] for menu_id in ancestors if menu_id in rules), None)

    def om_set_read_only(self, menu_id, value):
        """ Read only under a menu, or not: the rule of a menu with others below it, the rights
        of the data of a menu without. Back to what the menus above say, nothing is kept. """
        self._om_check_admin()
        self.ensure_one()
        menu = self.env['ir.ui.menu'].sudo().browse(menu_id).exists()
        if not menu:
            raise UserError(_("This menu no longer exists."))
        if menu.child_id:
            self._om_set_branch_read_only(menu, value)
            return True
        model_name = menu.action and self.env['om.access.app.wizard']._menu_model(menu)
        rights = LEVEL_RIGHTS['readonly' if value else 'full']
        self._om_set_data_rights(menu, model_name, dict(zip(PERM_FIELDS, rights)))
        line = self._om_model_line(model_name, create=False)
        from_menus = self.menu_rule_ids._om_rights_by_model().get(model_name)
        if line and from_menus:
            inherited = _om_inherited_values(from_menus)
            if all((line[name] or False) == (inherited.get(name) or False)
                   for name in PERM_FIELDS + MODEL_FLAGS + DOMAIN_FIELDS):
                line.unlink()
        return True

    def _om_set_branch_read_only(self, menu, value):
        """ Read only for everything below a menu, or not. A menu or a data below with a setting
        of its own (a record filter, no deleting) carries rights too, and they would win over
        those of the menu: they follow, but one without any access stays so. What is set apart
        below afterwards wins as usual. """
        read_only = LEVEL_RIGHTS['readonly']
        rights = dict(zip(PERM_FIELDS, read_only if value else LEVEL_RIGHTS['full']))
        inherited = self._om_inherited_rule(menu)

        def follow(line):
            current = tuple(line[name] for name in PERM_FIELDS)
            if value and current[0]:
                _om_write_changes(line, rights)
            elif not value and current == read_only:
                _om_write_changes(line, rights)

        data_before = self.menu_rule_ids._om_rights_by_model()
        self._om_set_menu_rights(menu, False, rights)
        for rule in self.menu_rule_ids:
            if rule.menu_id != menu and rule.menu_id.sudo().parent_path.startswith(menu.parent_path):
                follow(rule)
        rule = self.menu_rule_ids.filtered(lambda line: line.menu_id == menu)
        # without a rule above, no rule means full access
        default = dict(dict.fromkeys(PERM_FIELDS, True), records='all')
        if inherited:
            default = self._om_rule_values(inherited)
        if all((setting or False) == (default.get(name) or False)
               for name, setting in self._om_rule_values(rule).items()):
            rule.unlink()
        data_after = self.menu_rule_ids._om_rights_by_model()
        full = LEVEL_RIGHTS['full']
        for line in self.model_ids:
            model_name = line.model_id.model
            old, new = (found[model_name][0] if model_name in found else full
                        for found in (data_before, data_after))
            if old != new:
                follow(line)
                self._om_drop_if_empty(line)

    def _om_set_menu_reset(self, menu, model_name, change):
        self.menu_rule_ids.filtered(lambda line: line.menu_id == menu).unlink()

    def _om_config_menus(self, menu):
        """ The configuration submenus right under an app. """
        xmlids = menu.child_id.get_external_id()
        return menu.child_id.filtered(
            lambda child: 'config' in xmlids.get(child.id, '').split('.')[-1].lower()
            or (child.name or '').strip().lower() == 'configuration')

    def _om_set_level(self, menu, model_name, change):
        """ An access level on a menu with children: rights for all the data
        below, the configuration hidden for a user, the menu hidden for none. """
        level = change.get('level')
        if level not in LEVEL_RIGHTS:
            raise UserError(_("Unknown access level: %s", level))
        config = self._om_config_menus(menu)
        hidden = self.hidden_menu_ids - config - menu
        if level == 'user':
            hidden |= config
        if level == 'none':
            hidden |= menu
        self.hidden_menu_ids = hidden
        rule = self.menu_rule_ids.filtered(lambda line: line.menu_id == menu)
        if level in ('full', 'user'):
            rule.unlink()
        else:
            self._om_set_menu_rights(menu, model_name, dict(zip(PERM_FIELDS, LEVEL_RIGHTS[level])))

    def _om_set_hide_menu(self, menu, model_name, change):
        if change.get('hidden'):
            self.hidden_menu_ids |= menu
        else:
            self.hidden_menu_ids -= menu

    def _om_set_field(self, menu, model_name, change):
        field = self.env['ir.model.fields'].sudo()._get(model_name, change.get('field'))
        if not field:
            raise UserError(_("This field does not exist."))
        mode = change.get('mode')
        if mode not in FIELD_MODES:
            raise UserError(_("Unknown field mode: %s", mode))
        line = self.field_ids.filtered(lambda line: line.field_id == field)
        values = {'mode': mode, 'condition': (change.get('condition') or '').strip() or False}
        if 'no_export' in change:
            values['no_export'] = bool(change['no_export'])
        no_export = values.get('no_export', line.no_export)
        if mode == 'keep' and not no_export and not (line and (line.no_open or line.no_create or line.field_domain)):
            line.unlink()
        elif line:
            _om_write_changes(line, values)
        else:
            self.env['om.access.profile.field'].create(dict(
                values, profile_id=self.id, model_id=field.model_id.id, field_id=field.id))

    def _om_set_button(self, menu, model_name, change):
        button_type, name = change.get('button_type'), change.get('button_name')
        lines = self.button_ids.filtered(
            lambda line: line.model_id.model == model_name and line.button_type == button_type
            and line.button_name == name)
        mode = change.get('mode')
        if mode == 'visible':
            lines.unlink()
            return
        if mode not in ('hide', 'block', 'hide_block'):
            raise UserError(_("Unknown button mode: %s", mode))
        values = {'mode': mode, 'condition': (change.get('condition') or '').strip() or False}
        if lines:
            lines.write(values)
        else:
            self.env['om.access.profile.button'].create(dict(
                values, profile_id=self.id, model_id=self.env['ir.model']._get(model_name).id,
                view_type='any', button_type=button_type, button_name=name,
                button_label=change.get('label') or name))

    def _om_set_element(self, menu, model_name, change):
        element_type, name = change.get('element_type'), change.get('element_name') or ''
        line = self.element_ids.filtered(
            lambda line: line.model_id.model == model_name and line.element_type == element_type
            and (line.element_name or '') == name)
        if not change.get('hidden'):
            line.unlink()
            return
        values = {'condition': (change.get('condition') or '').strip() or False}
        if line:
            line.write(values)
        else:
            self.env['om.access.profile.element'].create(dict(
                values, profile_id=self.id, model_id=self.env['ir.model']._get(model_name).id,
                element_type=element_type, element_name=name, element_label=change.get('label') or name))

    def _om_set_print(self, menu, model_name, change):
        field_name = 'hidden_report_ids' if change.get('type') == 'ir.actions.report' \
            else ACTION_TYPES.get(change.get('type'))
        if not field_name:
            raise UserError(_("Unknown entry."))
        record = self.env[self._fields[field_name].comodel_name].sudo().browse(change.get('id')).exists()
        if change.get('hidden'):
            self[field_name] |= record
        else:
            self[field_name] -= record

    def _om_set_allowed(self, menu, model_name, change):
        kind = change.get('allowed_kind')
        if kind not in ALLOWED_KINDS:
            raise UserError(_("Unknown kind of allowed records: %s", kind))
        Allowed = self.env['om.access.allowed']
        lines = self.allowed_ids.filtered(lambda line: line.kind == kind)
        if 'per_user' in change:
            per_user = lines.filtered('per_user')
            if change['per_user'] and not per_user:
                Allowed.create({'profile_id': self.id, 'kind': kind, 'per_user': True})
            elif not change['per_user']:
                per_user.unlink()
        if change.get('add'):
            if not lines.filtered(lambda line: line.res_id == change['add'] and not line.per_user):
                Allowed.create({'profile_id': self.id, 'kind': kind, 'res_id': change['add']})
        if change.get('remove'):
            lines.filtered(lambda line: line.id == change['remove']).unlink()
