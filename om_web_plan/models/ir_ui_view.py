import re

from lxml import etree

from odoo import fields, models

from .om_web_plan import PLAN_FIELDS

PLAN_VALID_ATTRIBUTES = {
    '__validate__',  # ir.ui.view implementation detail
    'class',
    'js_class',
    'string',
    'color',
    'color_map',
    'label',
    'default_width',
    'default_height',
    'default_shape',
    'edit',
}
PLAN_FIELD_ATTRIBUTES = ('name', 'string', 'invisible')
PLAN_COLOR_TYPES = ('selection', 'many2one', 'boolean')
PLAN_SHAPES = ('rectangle', 'circle')
PLAN_NAMED_COLORS = ('primary', 'success', 'info', 'warning', 'danger', 'muted')
HEX_COLOR = re.compile(r'^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$')


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    type = fields.Selection(selection_add=[('plan', "Floor Plan")])

    def _get_view_info(self):
        return {'plan': {'icon': 'grid_view'}} | super()._get_view_info()

    def _postprocess_tag_plan(self, node, name_manager, node_info):
        names = [name.strip() for name in (node.get('color') or '').split(',')] + [node.get('label')]
        for fname in names:
            if fname and fname in name_manager.model._fields:
                name_manager.has_field(node, fname, node_info)
        for fname in PLAN_FIELDS:
            if fname in name_manager.model._fields:
                name_manager.has_field(node, fname, node_info)

    def _validate_tag_plan(self, node, name_manager, node_info):
        if not node_info['validate']:
            return
        env = self.env
        model = name_manager.model
        error = env['om.web.plan']._plan_model_error(model._name)
        if error:
            self._raise_view_error(
                env._("%s Add the floor plan position to the model first.", error), node)

        self._validate_plan_color(node, model)
        self._validate_plan_layout(node, model)
        for child in node.iterchildren(tag=etree.Element):
            self._validate_plan_child(child, model)

        remaining = set(node.attrib) - PLAN_VALID_ATTRIBUTES
        if remaining:
            self._raise_view_error(
                env._("Invalid attributes (%(invalid)s) in floor plan view. Attributes must be in (%(valid)s)",
                      invalid=', '.join(sorted(remaining)),
                      valid=', '.join(sorted(PLAN_VALID_ATTRIBUTES - {'__validate__'}))), node)

    def _validate_plan_color(self, node, model):
        env = self.env
        color = node.get('color')
        for fname in (color.split(',') if color else []):
            fname = fname.strip()
            field = model._fields.get(fname)
            if not field:
                self._raise_view_error(
                    env._("Field %(field)s used in attribute color does not exist on %(model)s.",
                          field=fname, model=model._name), node)
            if field.type not in PLAN_COLOR_TYPES:
                self._raise_view_error(
                    env._("Attribute color must be a selection, many2one or boolean field, %s is not.", fname),
                    node)
        if node.get('color_map'):
            if not color:
                self._raise_view_error(env._("Attribute color_map needs the attribute color."), node)
            for item in node.get('color_map').split(','):
                value, _sep, css = item.partition(':')
                css = css.strip()
                if not value.strip() or not (HEX_COLOR.match(css) or css in PLAN_NAMED_COLORS):
                    self._raise_view_error(
                        env._("Attribute color_map must list value:colour pairs separated by commas, the "
                              "colour as #RRGGBB or one of %(names)s; got %(item)s.",
                              names=', '.join(PLAN_NAMED_COLORS), item=item.strip()), node)

    def _validate_plan_layout(self, node, model):
        env = self.env
        label = node.get('label')
        if label and label not in model._fields:
            self._raise_view_error(
                env._("Field %(field)s used in attribute label does not exist on %(model)s.",
                      field=label, model=model._name), node)
        for attribute in ('default_width', 'default_height'):
            value = node.get(attribute)
            if value is None:
                continue
            try:
                number = float(value)
            except ValueError:
                number = 0
            if not 0 < number <= 100:
                self._raise_view_error(
                    env._("Attribute %s must be a percentage of the plan, above 0 and up to 100.", attribute),
                    node)
        if node.get('default_shape') and node.get('default_shape') not in PLAN_SHAPES:
            self._raise_view_error(
                env._("Attribute default_shape must be one of %s.", ', '.join(PLAN_SHAPES)), node)
        if node.get('edit') and node.get('edit').lower() not in ('0', '1', 'true', 'false'):
            self._raise_view_error(env._("Attribute edit must be 0 or 1."), node)

    def _validate_plan_child(self, child, model):
        env = self.env
        if child.tag != 'field':
            self._raise_view_error(
                env._("Floor plan view children can only be fields, got %s.", child.tag), child)
        child_name = child.get('name')
        if not child_name or child_name not in model._fields:
            self._raise_view_error(
                env._("Field %(field)s does not exist on %(model)s.", field=child_name, model=model._name),
                child)
        wrong = set(child.attrib) - set(PLAN_FIELD_ATTRIBUTES)
        if wrong:
            self._raise_view_error(
                env._("Invalid attributes (%(invalid)s) on a floor plan field. Attributes must be in "
                      "(%(valid)s)", invalid=', '.join(sorted(wrong)), valid=', '.join(PLAN_FIELD_ATTRIBUTES)),
                child)
