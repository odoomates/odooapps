import hashlib
import json
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain
from odoo.models import MAGIC_COLUMNS
from odoo.tools import format_date, html2plaintext
from odoo.tools.misc import formatLang

# Compared by identity: no value sent from outside is this object.
OWN_EDIT = object()

REVISION_FIELDS = {
    'om_revision', 'om_revision_state', 'om_revision_root_id', 'om_revision_from', 'om_revision_until',
}
CONTENT_LINES = {
    'lines': 'bom_line_ids',
    'byproducts': 'byproduct_ids',
    'operations': 'operation_ids',
}
# not part of the content of a revision
IGNORED_FIELDS = {
    'mrp.bom': {'active', 'sequence', 'om_change_control', *CONTENT_LINES.values()},
    'mrp.bom.line': {'bom_id', 'sequence'},
    'mrp.bom.byproduct': {'bom_id', 'sequence'},
    'mrp.routing.workcenter': {'bom_id', 'sequence', 'active'},
}
# part of the content although a plain copy leaves them out
ADDED_FIELDS = {
    'mrp.bom.byproduct': {'uom_id'},
    'mrp.routing.workcenter': {'blocked_by_operation_ids'},
}
# the same in every revision of a bill of materials
FIXED_FIELDS = ('product_tmpl_id', 'product_id', 'company_id')


def is_operation(field):
    return getattr(field, 'comodel_name', None) == 'mrp.routing.workcenter'


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    om_revision = fields.Integer(string="Revision", default=1, copy=False, readonly=True)
    om_revision_state = fields.Selection([
        ('proposed', "Proposed"),
        ('current', "In use"),
        ('old', "Earlier revision"),
    ], string="Revision Status", default='current', required=True, copy=False, readonly=True, index=True)
    om_revision_root_id = fields.Many2one(
        'mrp.bom', string="First Revision", copy=False, readonly=True, index='btree_not_null', ondelete='restrict')
    om_revision_from = fields.Datetime(string="In Use Since", copy=False, readonly=True)
    om_revision_until = fields.Datetime(string="In Use Until", copy=False, readonly=True)
    om_change_control = fields.Boolean(
        string="Change Control", copy=False,
        help="The content of this bill of materials is edited through engineering changes only.")
    om_change_ids = fields.One2many('om.mrp.change', 'new_bom_id', string="Change of the Revision", readonly=True)
    om_change_id = fields.Many2one(
        'om.mrp.change', string="Engineering Change", compute='_compute_om_change_id', compute_sudo=True)
    om_current_bom_id = fields.Many2one(
        'mrp.bom', string="Revision in Use", compute='_compute_om_revision_info', compute_sudo=True)
    om_revision_count = fields.Integer(compute='_compute_om_revision_info', compute_sudo=True)
    om_change_count = fields.Integer(compute='_compute_om_revision_info', compute_sudo=True)
    om_open_change_count = fields.Integer(compute='_compute_om_revision_info', compute_sudo=True)

    _om_one_revision_in_use = models.UniqueIndex(
        "(COALESCE(om_revision_root_id, id)) WHERE om_revision_state = 'current'",
        "Only one revision of a bill of materials can be in use.")
    _om_active_revision = models.Constraint(
        "CHECK (om_revision_state = 'current' OR active IS NOT TRUE)",
        "Only the revision in use of a bill of materials can be active.")

    @api.depends('om_change_ids')
    def _compute_om_change_id(self):
        for bom in self:
            bom.om_change_id = bom.om_change_ids[:1]

    @api.depends('om_revision_root_id', 'om_revision_state')
    def _compute_om_revision_info(self):
        for bom in self:
            family = bom._origin._om_plm_family()
            changes = self.env['om.mrp.change'].search([('root_bom_id', 'in', bom._origin._om_plm_root().ids)])
            bom.om_current_bom_id = family.filtered(lambda b: b.om_revision_state == 'current')
            bom.om_revision_count = len(family.filtered(lambda b: b.om_revision_state != 'proposed'))
            bom.om_change_count = len(changes)
            bom.om_open_change_count = len(changes.filtered('is_open'))

    @api.depends('code', 'om_revision', 'om_revision_state')
    def _compute_display_name(self):
        res = super()._compute_display_name()
        for bom in self:
            if bom.om_revision_state == 'proposed':
                bom.display_name = self.env._("%s (proposed)", bom.display_name)
            elif bom.om_revision_state == 'old' or bom.om_revision > 1:
                bom.display_name = self.env._(
                    "%(bom)s (Rev. %(number)s)", bom=bom.display_name, number=bom.om_revision)
        return res

    # ------------------------------------------------------------------
    # Rules of the revisions
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._om_plm_check_protected(vals)
            # the same defaults whatever the context asks
            vals.setdefault('om_revision', 1)
            vals.setdefault('om_revision_state', 'current')
            for name in ('om_revision_root_id', 'om_revision_from', 'om_revision_until'):
                vals.setdefault(name, False)
        return super().create(vals_list)

    def write(self, vals):
        self._om_plm_check_protected(vals)
        if 'om_change_control' in vals and not self.env.su \
                and not self.env.user.has_group('om_mrp_plm.group_plm_manager'):
            raise AccessError(self.env._("Only an administrator of the engineering changes sets the change control."))
        boms = self
        if vals.get('active') and 'om_revision_state' not in vals:
            kept = self.filtered(lambda bom: bom.om_revision_state != 'current')
            if kept:
                # unarchiving a product writes on all its bills of materials: its other revisions stay as they are
                boms = self - kept
                others = {name: value for name, value in vals.items() if name != 'active'}
                if not boms:
                    kept._om_plm_raise_not_in_use()
                if others:
                    kept.write(others)
        edited = self._om_plm_content_names() & vals.keys()
        if edited:
            boms._om_plm_check_edit(edited)
        res = super(MrpBom, boms).write(vals)
        if edited:
            boms._om_plm_edited()
        return res

    def action_unarchive(self):
        if self and all(bom.om_revision_state != 'current' for bom in self):
            self._om_plm_raise_not_in_use()
        return super().action_unarchive()

    @api.model
    def _bom_find(self, products, picking_type=None, company_id=False, bom_type=False):
        boms = super()._bom_find(products, picking_type=picking_type, company_id=company_id, bom_type=bom_type)
        # set where the moves of an earlier revision of a kit are counted: {first revision: revision of the moves}
        kits = self.env.context.get('om_plm_kits')
        if kits:
            for product, bom in boms.items():
                if bom and bom.type == 'phantom':
                    boms[product] = self.browse(kits.get(bom._om_plm_root().id, bom.id))
        return boms

    @api.ondelete(at_uninstall=False)
    def _unlink_except_om_revisions(self):
        changes = self.env['om.mrp.change'].sudo().search(Domain.OR(
            Domain(name, 'in', self.ids) for name in ('base_bom_id', 'new_bom_id', 'root_bom_id', 'restored_bom_id')))
        if changes:
            raise UserError(self.env._(
                "%(bom)s belongs to engineering changes (%(changes)s). Archive it instead, or delete the changes "
                "first when they were not put in use.",
                bom=self[:1].display_name, changes=', '.join(changes.mapped('code'))))

    def _om_plm_raise_not_in_use(self):
        raise UserError(self.env._(
            "%(bom)s is not the revision in use. To go back to an earlier revision, use Bring Back on it: this "
            "prepares a new change.", bom=self[:1].display_name))

    def _om_plm_raise_old(self):
        raise UserError(self.env._(
            "%s is an earlier revision, kept as it was. Propose a change of the revision in use instead.",
            self[:1].display_name))

    @api.model
    def _om_plm_check_protected(self, vals):
        if not self.env.su and REVISION_FIELDS & vals.keys():
            raise AccessError(self.env._("The revision of a bill of materials is set by its engineering changes."))

    def _om_plm_check_not_proposed(self):
        for bom in self.sudo():
            if bom.om_revision_state == 'proposed':
                raise ValidationError(self.env._("%s: it can be used once its change is put in use.", bom.display_name))

    def _om_plm_check_edit(self, names=()):
        """ Called before any edit of the content: what is written in `self`, and whether it can be. """
        if self.env.su or self.env.context.get('om_plm_own_edit') is OWN_EDIT:
            return
        for bom in self.sudo():
            if bom.om_revision_state == 'old':
                bom._om_plm_raise_old()
            if bom.om_revision_state == 'proposed':
                change = bom.om_change_id
                if change and not change.is_open:
                    raise UserError(self.env._("%s is cancelled: open it again to edit its proposal.",
                                               change.display_name))
                if fixed := set(FIXED_FIELDS) & set(names):
                    raise UserError(self.env._(
                        "The product, the variant and the company are the same in every revision (%s).",
                        ', '.join(self._fields[name].string for name in sorted(fixed))))
            elif bom.om_change_control:
                raise UserError(self.env._(
                    "%s is under change control: propose a change instead of editing it.", bom.display_name))
        # an edit and the switch to another revision wait for each other
        shared = self.filtered(lambda bom: bom.sudo().om_revision_state == 'proposed')
        shared |= self._om_plm_with_open_changes()
        shared.sudo().lock_for_update(allow_referencing=True)

    def _om_plm_edited(self):
        """ Called after any edit of the content: the approvals given to another content are asked again. """
        proposals = self.sudo().filtered(lambda bom: bom.om_revision_state == 'proposed')
        if proposals:
            proposals.om_change_ids.filtered('is_open')._proposal_edited(self.env.user)

    # ------------------------------------------------------------------
    # Revisions of the same bill of materials
    # ------------------------------------------------------------------

    def _om_plm_root(self):
        return self.browse({bom.om_revision_root_id.id or bom.id for bom in self.sudo()})

    def _om_plm_family(self):
        roots = self.sudo()._om_plm_root().ids
        if not roots:
            return self.browse()
        return self.sudo().with_context(active_test=False).search(
            ['|', ('id', 'in', roots), ('om_revision_root_id', 'in', roots)], order='om_revision, id')

    def _om_plm_current(self):
        return self._om_plm_family().filtered(lambda bom: bom.om_revision_state == 'current')

    def _om_plm_with_open_changes(self):
        """ :return: the bills of materials in use among `self` with a change being prepared """
        current = self.filtered(lambda bom: bom.sudo().om_revision_state == 'current')
        if not current:
            return current
        roots = self.env['om.mrp.change'].sudo().search([
            ('root_bom_id', 'in', current._om_plm_root().ids), ('is_open', '=', True)]).root_bom_id
        return current.filtered(lambda bom: bom._om_plm_root() <= roots)

    def _om_plm_new_proposal(self, root):
        """ :return: a copy of `self` as a proposal, its lines known as the same ones in `root`'s revisions """
        self.ensure_one()
        source = self.sudo().with_context(active_test=True)
        proposal = source.copy({
            'active': False,
            'om_revision': 0,
            'om_revision_state': 'proposed',
            'om_revision_root_id': root.id,
        })
        for name in CONTENT_LINES.values():
            for line, copied in zip(source[name], proposal[name].sorted('id'), strict=True):
                copied.om_plm_key = line._om_plm_get_key()
                self._om_plm_restore_texts(line, copied)
        return proposal

    @api.model
    def _om_plm_restore_texts(self, record, copied):
        """ The texts changed by a copy, as a title with "(copy)", are the ones of the original again. """
        for name in self._om_plm_field_names(record._name):
            field = record._fields[name]
            if field.type == 'one2many':
                for line, copied_line in zip(record[name], copied[name].sorted('id'), strict=False):
                    self._om_plm_restore_texts(line, copied_line)
            elif field.type == 'char' and not field.readonly and copied[name] != record[name]:
                copied[name] = record[name]

    # ------------------------------------------------------------------
    # Content: what a revision is made of
    # ------------------------------------------------------------------

    @api.model
    def _om_plm_field_names(self, model_name):
        """ :return: the stored fields kept by a copy of a record of the model, the ones of other modules too """
        ignored = IGNORED_FIELDS.get(model_name, {'sequence'}) | REVISION_FIELDS | {'om_plm_key', *MAGIC_COLUMNS}
        return [
            name for name, field in self.env[model_name]._fields.items()
            if name in ADDED_FIELDS.get(model_name, ())
            or (name not in ignored and field.store and field.copy and not field.related)
        ]

    @api.model
    def _om_plm_content_names(self):
        return {*self._om_plm_field_names('mrp.bom'), *CONTENT_LINES.values()}

    def _om_plm_value(self, record, name):
        field, value = record._fields[name], record[name]
        if field.type == 'many2one':
            if is_operation(field):
                return value._om_plm_get_key() if value else False
            return value.id
        if field.type == 'many2many':
            if is_operation(field):
                return sorted(operation._om_plm_get_key() for operation in value)
            return sorted(value.ids)
        if field.type == 'one2many':
            names = [n for n in self._om_plm_field_names(field.comodel_name) if n != field.inverse_name]
            return [{n: self._om_plm_value(line, n) for n in names} for line in value]
        if field.type in ('float', 'monetary'):
            digits = field.get_digits(self.env) if field.type == 'float' else None
            return round(value or 0.0, digits[1] if digits else 6)
        if field.type == 'binary':
            return hashlib.sha256(getattr(value, 'content', value)).hexdigest() if value else False
        if getattr(field, 'translate', False):
            return field._get_stored_translations(record) or False
        return value or False

    def _om_plm_snapshot(self):
        """ :return: the content of the bill of materials as plain values, to compare it with another one or with
                     itself later. One entry per section, the sections with lines as lists. """
        self.ensure_one()
        bom = self.sudo().with_context(bin_size=False, active_test=True)
        snapshot = {'bom': {name: self._om_plm_value(bom, name) for name in self._om_plm_field_names(bom._name)}}
        for section, lines_name in CONTENT_LINES.items():
            names = self._om_plm_field_names(bom[lines_name]._name)
            snapshot[section] = [
                {'key': line._om_plm_get_key(), **{name: self._om_plm_value(line, name) for name in names}}
                for line in bom[lines_name].sorted() if section != 'operations' or line.active
            ]
        return json.loads(json.dumps(snapshot, default=str))

    # ------------------------------------------------------------------
    # Comparison
    # ------------------------------------------------------------------

    @api.model
    def _om_plm_sections(self):
        """ :return: per section of a snapshot: its title, its model, the fields that name a line """
        return {
            'bom': (self.env._("Bill of materials"), 'mrp.bom', ()),
            'lines': (self.env._("Components"), 'mrp.bom.line',
                      ('product_id', 'bom_product_template_attribute_value_ids')),
            'operations': (self.env._("Operations"), 'mrp.routing.workcenter', ('name',)),
            'byproducts': (self.env._("By-products"), 'mrp.bom.byproduct',
                           ('product_id', 'bom_product_template_attribute_value_ids')),
        }

    @api.model
    def _om_plm_pairs(self, old_lines, new_lines, naming):
        """ :return: the pairs (old line, new line) that are the same one, None on the side where there is none.
                     The same key first, then the same name: a line removed and typed again is not a change. """
        news = {line['key']: line for line in new_lines}
        pairs = [(line, news.pop(line['key'], None)) for line in old_lines]
        for count in range(len(naming), 0, -1):
            def name_of(line, names=naming[:count]):
                return json.dumps([line.get(name) for name in names])
            by_name = defaultdict(list)
            for line in news.values():
                by_name[name_of(line)].append(line)
            for index, (old, new) in enumerate(pairs):
                if new is None and (same := by_name[name_of(old)]):
                    pairs[index] = (old, same.pop(0))
                    news.pop(pairs[index][1]['key'])
        return pairs + [(None, line) for line in news.values()]

    @api.model
    def _om_plm_differences(self, old, new):
        """ The differences between two snapshots, as values. A field known to one of them only was added or
        removed by a module since: it says nothing.

        :return: a list of (section, kind, old line, new line, field name)
        """
        differences = [
            ('bom', 'changed', old['bom'], new['bom'], name)
            for name in old['bom'] if name in new['bom'] and old['bom'][name] != new['bom'][name]
        ]
        sections = self._om_plm_sections()
        operations = {}  # key of an operation in `new`: its key in `old`

        def same_keys(value):
            if isinstance(value, list):
                return sorted(operations.get(key, key) for key in value)
            return operations.get(value, value)

        for section in sorted(set(old) & set(new) & set(sections) - {'bom'}, key=['operations', *sections].index):
            _title, model_name, naming = sections[section]
            pairs = self._om_plm_pairs(old[section], new[section], naming)
            if section == 'operations':
                operations = {b['key']: a['key'] for a, b in pairs if a and b}
                order_old = [a['key'] for a in old[section] if a['key'] in operations.values()]
                order_new = [operations[b['key']] for b in new[section] if b['key'] in operations]
                if order_old != order_new:
                    differences.append((section, 'order', old, new, None))
            for a, b in pairs:
                if not a or not b:
                    differences.append((section, 'added' if b else 'removed', a, b, None))
                    continue
                for name in a:
                    if name == 'key' or name not in b:
                        continue
                    field = self.env[model_name]._fields.get(name)
                    if a[name] != (same_keys(b[name]) if is_operation(field) else b[name]):
                        differences.append((section, 'changed', a, b, name))
        return sorted(differences, key=lambda difference: [*sections].index(difference[0]))

    @api.model
    def _om_plm_labels(self, model_name, names):
        labels = {
            name: field['string']
            for name, field in self.env[model_name].sudo().fields_get(names, ['string']).items()
        }
        for name, label in (
            ('time_cycle_manual', self.env._("Duration (minutes)")),
            ('time_mode_batch', self.env._("Computed on the Last Work Orders")),
        ):
            if name in labels:
                labels[name] = label
        return labels

    @api.model
    def _om_plm_format(self, model_name, name, value, operations):
        """ :return: a value of a snapshot as text. `operations`: the names of the operations per key """
        field = self.env[model_name]._fields.get(name)
        if field is None:
            return str(value) if value else ''
        if field.type == 'boolean':
            return self.env._("Yes") if value else self.env._("No")
        if field.type in ('float', 'integer', 'monetary'):
            decimals = len(f'{value or 0:.6f}'.rstrip('0').partition('.')[2])
            return formatLang(self.env, value or 0, digits=decimals)
        if not value:
            return ''
        if is_operation(field):
            return ', '.join(operations.get(key, '?') for key in (value if isinstance(value, list) else [value]))
        if field.type in ('many2one', 'many2many'):
            records = self.env[field.comodel_name].sudo().browse(value).exists()
            return ', '.join(records.mapped('display_name')) or '?'
        if field.type == 'one2many':
            return '; '.join(self._om_plm_describe(field.comodel_name, line, operations) for line in value)
        if field.type == 'selection':
            return dict(field._description_selection(self.env)).get(value, value)
        if field.type == 'binary':
            return self.env._("file %s", value[:8])
        if field.type == 'date':
            return format_date(self.env, value)
        if isinstance(value, dict):
            value = value.get(self.env.lang) or value.get('en_US') or next(iter(value.values()))
        return html2plaintext(value).strip() if field.type == 'html' else str(value)

    @api.model
    def _om_plm_describe(self, model_name, line, operations, skip=()):
        names = sorted((name for name in line if name != 'key' and name not in skip and line[name]),
                       key=lambda name: name != 'product_qty')
        labels = self._om_plm_labels(model_name, names)
        return ', '.join(
            f"{labels.get(name, name)}: {self._om_plm_format(model_name, name, line[name], operations)}"
            for name in names)

    @api.model
    def _om_plm_compare(self, old, new):
        """ :return: the differences between two snapshots as texts, grouped by section:
                     [{'title', 'rows': [{'kind', 'item', 'label', 'old', 'new'}]}] """
        sections = self._om_plm_sections()
        names_old, names_new = (
            {line['key']: line['name'] for line in snapshot['operations']} for snapshot in (old, new))
        result = {}
        for section, kind, a, b, name in self._om_plm_differences(old, new):
            title, model_name, naming = sections[section]
            row = {'kind': kind, 'item': '', 'label': '', 'old': '', 'new': ''}
            if section != 'bom' and kind != 'order':
                line, names = (a, names_old) if a else (b, names_new)
                row['item'] = ' - '.join(filter(None, (
                    self._om_plm_format(model_name, key, line.get(key), names) for key in naming)))
            if kind == 'order':
                row['label'] = self.env._("Order of the operations")
                row['old'] = ', '.join(line['name'] for line in a[section])
                row['new'] = ', '.join(line['name'] for line in b[section])
            elif kind == 'changed':
                row['label'] = self._om_plm_labels(model_name, [name]).get(name, name)
                row['old'] = self._om_plm_format(model_name, name, a[name], names_old)
                row['new'] = self._om_plm_format(model_name, name, b[name], names_new)
            elif kind == 'added':
                row['new'] = self._om_plm_describe(model_name, b, names_new, naming)
            else:
                row['old'] = self._om_plm_describe(model_name, a, names_old, naming)
            result.setdefault(section, {'title': title, 'rows': []})['rows'].append(row)
        return list(result.values())

    @api.model
    def _om_plm_comparison_html(self, old, new, old_title, new_title):
        sections = self._om_plm_compare(old, new)
        if not sections:
            return False
        return self.env['ir.qweb']._render('om_mrp_plm.comparison', {
            'sections': sections, 'old_title': old_title, 'new_title': new_title})

    # ------------------------------------------------------------------
    # Where used
    # ------------------------------------------------------------------

    @api.model
    def _om_plm_where_used(self, products):
        """ The bills of materials in use that need `products`, directly or through other products. Every product is
        looked at once: this ends whatever the bills of materials say.

        :return: a list of (level, line of a bill of materials, products made with it)
        """
        result, seen, level = [], products, 1
        while products:
            lines = self.env['mrp.bom.line'].search([('product_id', 'in', products.ids), ('bom_id.active', '=', True)])
            made = self.env['product.product']
            for line in lines.sorted(lambda line: (line.bom_id.product_tmpl_id.display_name or '', line.id)):
                parents = line.bom_id.product_id or line.bom_id.product_tmpl_id.product_variant_ids.filtered(
                    lambda product, line=line: not line._skip_bom_line(
                        product, line.bom_product_template_attribute_value_ids))
                result.append((level, line, parents))
                made |= parents
            products = made - seen
            seen |= made
            level += 1
        return result

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    def action_om_propose_change(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("New Engineering Change"),
            'res_model': 'om.mrp.change',
            'view_mode': 'form',
            'context': {'default_base_bom_id': self.id},
        }

    def action_om_bring_back(self):
        self.ensure_one()
        if self.om_revision_state != 'old':
            raise UserError(self.env._("Only an earlier revision can be brought back."))
        change = self.env['om.mrp.change'].create({
            'name': self.env._("Bring back revision %s", self.om_revision),
            'base_bom_id': self.om_current_bom_id.id,
            'restored_bom_id': self.id,
        })
        return change._get_records_action()

    def action_om_changes(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_mrp_plm.action_om_mrp_change')
        action['domain'] = [('root_bom_id', '=', self.sudo()._om_plm_root().id)]
        action['context'] = {'default_base_bom_id': self.om_current_bom_id.id}
        return action

    def action_om_revisions(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_mrp_plm.action_mrp_bom_revisions')
        action['domain'] = [
            ('id', 'in', self._om_plm_family().filtered(lambda bom: bom.om_revision_state != 'proposed').ids)]
        return action

    def action_om_compare(self):
        self.ensure_one()
        current = self.om_current_bom_id
        if self == current:
            earlier = self._om_plm_family().filtered(lambda bom: bom.om_revision_state == 'old')
            old, new = earlier.sorted('om_revision')[-1:], current
        elif self.om_revision_state == 'proposed':
            old, new = current, self
        else:
            old, new = self, current
        compare = self.env['om.mrp.bom.compare'].create({'old_bom_id': (old or new).id, 'new_bom_id': new.id})
        return compare._get_records_action(name=self.env._("Compare Revisions"), target='new')

    def action_om_where_used(self):
        self.ensure_one()
        products = self.product_id or self.product_tmpl_id.product_variant_ids
        return self.env['om.mrp.where.used']._open_for(products)
