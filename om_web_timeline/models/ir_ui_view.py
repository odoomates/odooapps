import re

from lxml import etree

from odoo import fields, models

TIMELINE_VALID_ATTRIBUTES = {
    '__validate__',  # ir.ui.view implementation detail
    'class',
    'js_class',
    'string',
    'date',
    'title',
    'icon',
    'color',
    'amount',
    'scale',
    'limit',
}
TIMELINE_FIELD_ATTRIBUTES = {'name', 'string', 'invisible', 'widget', 'groups'}
TIMELINE_SCALES = ('day', 'month', 'year')
TIMELINE_COLOR_TYPES = ('selection', 'many2one', 'char', 'boolean')
TIMELINE_AMOUNT_TYPES = ('integer', 'float', 'monetary')
TIMELINE_ICON = re.compile(r'^[a-z0-9_]+$')


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    type = fields.Selection(selection_add=[('timeline', "Timeline")])

    def _get_view_info(self):
        return {'timeline': {'icon': 'view_timeline'}} | super()._get_view_info()

    def _postprocess_tag_timeline(self, node, name_manager, node_info):
        for attribute in ('date', 'title', 'color', 'amount'):
            fname = node.get(attribute)
            if fname and fname in name_manager.model._fields:
                name_manager.has_field(node, fname, node_info)

    def _validate_tag_timeline(self, node, name_manager, node_info):
        if not node_info['validate']:
            return
        env = self.env
        model = name_manager.model
        wrong = set(node.attrib) - TIMELINE_VALID_ATTRIBUTES
        if wrong:
            self._raise_view_error(
                env._("Invalid attributes (%(invalid)s) in timeline view. Attributes must be in (%(valid)s)",
                      invalid=', '.join(sorted(wrong)),
                      valid=', '.join(sorted(TIMELINE_VALID_ATTRIBUTES - {'__validate__'}))), node)
        date = node.get('date')
        if not date:
            self._raise_view_error(env._("Timeline view must define the attribute date."), node)
        field = model._fields.get(date)
        if not field or field.type not in ('date', 'datetime') or not (field.store or field.inherited):
            self._raise_view_error(
                env._("Attribute date must be a stored date or datetime field of %(model)s, %(field)s is not.",
                      model=model._name, field=date), node)
        title = node.get('title')
        if title and title not in model._fields:
            self._raise_view_error(
                env._("Field %(field)s used in attribute title does not exist on %(model)s.",
                      field=title, model=model._name), node)
        color = node.get('color')
        if color:
            field = model._fields.get(color)
            if not field or field.type not in TIMELINE_COLOR_TYPES:
                self._raise_view_error(
                    env._("Attribute color must be a selection, many2one, text or boolean field of %(model)s, "
                          "%(field)s is not.", model=model._name, field=color), node)
        amount = node.get('amount')
        if amount:
            field = model._fields.get(amount)
            if not field or field.type not in TIMELINE_AMOUNT_TYPES:
                self._raise_view_error(
                    env._("Attribute amount must be a number or amount field of %(model)s, %(field)s is not.",
                          model=model._name, field=amount), node)
        self._validate_timeline_display(node)
        for child in node.iterchildren(tag=etree.Element):
            self._validate_timeline_child(child, model)

    def _validate_timeline_display(self, node):
        env = self.env
        icon = node.get('icon')
        if icon and not TIMELINE_ICON.match(icon):
            self._raise_view_error(
                env._("Attribute icon must be the name of an icon, e.g. shopping_cart, got %s.", icon), node)
        scale = node.get('scale')
        if scale and scale not in TIMELINE_SCALES:
            self._raise_view_error(
                env._("Attribute scale must be one of %s.", ', '.join(TIMELINE_SCALES)), node)
        limit = node.get('limit')
        if limit and not (limit.isdigit() and 0 < int(limit) <= 200):
            self._raise_view_error(env._("Attribute limit must be a number from 1 to 200."), node)

    def _validate_timeline_child(self, child, model):
        env = self.env
        if child.tag != 'field':
            self._raise_view_error(
                env._("Timeline view children can only be fields, got %s.", child.tag), child)
        child_name = child.get('name')
        if not child_name or child_name not in model._fields:
            self._raise_view_error(
                env._("Field %(field)s does not exist on %(model)s.", field=child_name, model=model._name),
                child)
        wrong = set(child.attrib) - TIMELINE_FIELD_ATTRIBUTES
        if wrong:
            self._raise_view_error(
                env._("Invalid attributes (%(invalid)s) on a timeline field. Attributes must be in (%(valid)s)",
                      invalid=', '.join(sorted(wrong)), valid=', '.join(sorted(TIMELINE_FIELD_ATTRIBUTES))),
                child)
