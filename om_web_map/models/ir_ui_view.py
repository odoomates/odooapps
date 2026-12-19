from lxml import etree

from odoo import fields, models

MAP_VALID_ATTRIBUTES = {
    '__validate__',  # ir.ui.view implementation detail
    'class',
    'js_class',
    'string',
    'sample',
    'res_partner',
    'default_order',
    'limit',
    'routing',
    'hide_name',
    'hide_address',
    'panel_title',
}
MAP_BOOLEAN_ATTRIBUTES = ('routing', 'hide_name', 'hide_address')
MAP_FIELD_ATTRIBUTES = ('name', 'string', 'invisible')


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    type = fields.Selection(selection_add=[('map', "Map")])

    def _get_view_info(self):
        return {'map': {'icon': 'map'}} | super()._get_view_info()

    def _postprocess_tag_map(self, node, name_manager, node_info):
        fname = node.get('res_partner')
        if fname and fname != 'id' and fname in name_manager.model._fields:
            name_manager.has_field(node, fname, node_info)

    def _validate_tag_map(self, node, name_manager, node_info):
        if not node_info['validate']:
            return
        self._validate_map_partner(node, name_manager, node_info)
        self._validate_map_attributes(node, name_manager.model)
        for child in node.iterchildren(tag=etree.Element):
            self._validate_map_child(child, name_manager.model)

        remaining = set(node.attrib) - MAP_VALID_ATTRIBUTES
        if remaining:
            self._raise_view_error(
                self.env._("Invalid attributes (%(invalid)s) in map view. Attributes must be in (%(valid)s)",
                      invalid=', '.join(sorted(remaining)),
                      valid=', '.join(sorted(MAP_VALID_ATTRIBUTES - {'__validate__'}))), node)

    def _validate_map_partner(self, node, name_manager, node_info):
        env = self.env
        model = name_manager.model
        fname = node.get('res_partner')
        if not fname:
            self._raise_view_error(env._("Map view must define the attribute res_partner."), node)
        if fname == 'id':
            if model._name != 'res.partner':
                self._raise_view_error(
                    env._("res_partner=\"id\" can only be used on contacts, use a many2one to contacts "
                          "on %s.", model._name), node)
            return
        field = model._fields.get(fname)
        if not field:
            self._raise_view_error(
                env._("Field %(field)s used in attribute res_partner does not exist on %(model)s.",
                      field=fname, model=model._name), node)
        if field.type != 'many2one' or field.comodel_name != 'res.partner':
            self._raise_view_error(
                env._("Attribute res_partner must be a many2one field to contacts, %s is not.", fname), node)
        name_manager.has_field(node, fname, node_info)

    def _validate_map_attributes(self, node, model):
        env = self.env
        for attribute in MAP_BOOLEAN_ATTRIBUTES:
            if node.get(attribute) and node.get(attribute).lower() not in ('0', '1', 'true', 'false'):
                self._raise_view_error(
                    env._("Attribute %s must be 0 or 1.", attribute), node)
        if node.get('limit') and not (node.get('limit').isdigit() and int(node.get('limit')) > 0):
            self._raise_view_error(env._("Attribute limit must be a positive number."), node)
        for item in (node.get('default_order') or '').split(','):
            order_field = item.strip().split(' ')[0]
            if order_field and order_field not in model._fields:
                self._raise_view_error(
                    env._("Field %(field)s used in attribute default_order does not exist on %(model)s.",
                          field=order_field, model=model._name), node)

    def _validate_map_child(self, child, model):
        env = self.env
        if child.tag != 'field':
            self._raise_view_error(
                env._("Map view children can only be fields, got %s.", child.tag), child)
        child_name = child.get('name')
        if not child_name or child_name not in model._fields:
            self._raise_view_error(
                env._("Field %(field)s does not exist on %(model)s.", field=child_name, model=model._name),
                child)
        wrong = set(child.attrib) - set(MAP_FIELD_ATTRIBUTES)
        if wrong:
            self._raise_view_error(
                env._("Invalid attributes (%(invalid)s) on a map field. Attributes must be in (%(valid)s)",
                      invalid=', '.join(sorted(wrong)), valid=', '.join(MAP_FIELD_ATTRIBUTES)), child)
