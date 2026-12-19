from lxml import etree

from odoo import fields, models

from .models import AGGREGATORS, BEST_MODES, BEST_TYPES, COMPARE_MAX, NUMERIC_TYPES

COMPARE_VALID_ATTRIBUTES = {
    '__validate__',  # ir.ui.view implementation detail
    'class',
    'js_class',
    'string',
    'highlight',
    'max',
    'image',
}
COMPARE_FIELD_ATTRIBUTES = {'name', 'string', 'best', 'invisible', 'widget', 'groups'}
COMPARE_GROUP_ATTRIBUTES = {'name', 'string', 'invisible', 'groups'}
COMPARE_MATRIX_ATTRIBUTES = {
    'field', 'row', 'value', 'aggregator', 'best', 'currency', 'string', 'invisible', 'groups',
}
BOOLEAN_VALUES = ('0', '1', 'true', 'false')


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    type = fields.Selection(selection_add=[('compare', "Compare")])

    def _get_view_info(self):
        return {'compare': {'icon': 'view_column'}} | super()._get_view_info()

    def _postprocess_tag_compare(self, node, name_manager, node_info):
        image = node.get('image')
        if image and image in name_manager.model._fields:
            name_manager.has_field(node, image, node_info)

    def _validate_tag_compare(self, node, name_manager, node_info):
        if not node_info['validate']:
            return
        env = self.env
        model = name_manager.model
        self._compare_check_attributes(node, COMPARE_VALID_ATTRIBUTES, env._("compare view"))
        if node.get('highlight') and node.get('highlight').lower() not in BOOLEAN_VALUES:
            self._raise_view_error(env._("Attribute highlight must be 0 or 1."), node)
        if node.get('max'):
            try:
                max_records = int(node.get('max'))
            except ValueError:
                max_records = 0
            if not 2 <= max_records <= COMPARE_MAX:
                self._raise_view_error(
                    env._("Attribute max must be a number of records from 2 to %s.", COMPARE_MAX), node)
        image = node.get('image')
        if image:
            field = model._fields.get(image)
            if not field or field.type != 'binary':
                self._raise_view_error(
                    env._("Attribute image must be an image field of %(model)s, %(field)s is not.",
                          model=model._name, field=image), node)

        for child in node.iterchildren(tag=etree.Element):
            if child.tag == 'group':
                self._compare_check_attributes(child, COMPARE_GROUP_ATTRIBUTES, env._("compare group"))
                for item in child.iterchildren(tag=etree.Element):
                    self._compare_check_item(item, model)
            else:
                self._compare_check_item(child, model, group_allowed=True)

    def _compare_check_attributes(self, node, valid, where):
        wrong = set(node.attrib) - set(valid)
        if wrong:
            self._raise_view_error(
                self.env._("Invalid attributes (%(invalid)s) in %(where)s. Attributes must be in (%(valid)s)",
                           invalid=', '.join(sorted(wrong)), where=where,
                           valid=', '.join(sorted(set(valid) - {'__validate__'}))), node)

    def _compare_check_item(self, node, model, group_allowed=False):
        env = self.env
        if node.tag == 'field':
            self._compare_check_attributes(node, COMPARE_FIELD_ATTRIBUTES, env._("compare field"))
            best = node.get('best')
            if best:
                field = model._fields.get(node.get('name'))
                if best not in BEST_MODES:
                    self._raise_view_error(env._("Attribute best must be min or max, got %s.", best), node)
                if field and field.type not in BEST_TYPES:
                    self._raise_view_error(
                        env._("Attribute best needs a number, amount or date field, %s is not.", field.name), node)
        elif node.tag == 'matrix':
            self._compare_check_matrix(node, model)
        else:
            tags = 'field, group, matrix' if group_allowed else 'field, matrix'
            self._raise_view_error(
                env._("Compare view children can only be %(tags)s, got %(tag)s.", tags=tags, tag=node.tag), node)

    def _compare_check_matrix(self, node, model):
        env = self.env
        self._compare_check_attributes(node, COMPARE_MATRIX_ATTRIBUTES, env._("compare matrix"))
        for attribute in ('field', 'row', 'value'):
            if not node.get(attribute):
                self._raise_view_error(env._("Matrix must define the attribute %s.", attribute), node)
        field = model._fields.get(node.get('field'))
        if not field or field.type not in ('one2many', 'many2many'):
            self._raise_view_error(
                env._("Attribute field of a matrix must be a one2many or many2many field of %(model)s, "
                      "%(field)s is not.", model=model._name, field=node.get('field')), node)
        lines = self.env[field.comodel_name]
        for attribute in ('row', 'value'):
            if node.get(attribute) not in lines._fields:
                self._raise_view_error(
                    env._("Field %(field)s used in attribute %(attribute)s does not exist on %(model)s.",
                          field=node.get(attribute), attribute=attribute, model=lines._name), node)
        currency = node.get('currency')
        if currency:
            currency_field = lines._fields.get(currency)
            if not currency_field or currency_field.type != 'many2one' or currency_field.comodel_name != 'res.currency':
                self._raise_view_error(
                    env._("Attribute currency of a matrix must be a currency field of %(model)s, %(field)s is not.",
                          model=lines._name, field=currency), node)
            if lines._fields[node.get('value')].type not in NUMERIC_TYPES:
                self._raise_view_error(env._("Attribute currency of a matrix needs a numeric value field."), node)
        aggregator = node.get('aggregator')
        if aggregator and aggregator not in AGGREGATORS:
            self._raise_view_error(
                env._("Attribute aggregator must be one of %s.", ', '.join(AGGREGATORS)), node)
        best = node.get('best')
        if best:
            if best not in BEST_MODES:
                self._raise_view_error(env._("Attribute best must be min or max, got %s.", best), node)
            if lines._fields[node.get('value')].type not in NUMERIC_TYPES:
                self._raise_view_error(env._("Attribute best of a matrix needs a numeric value field."), node)
