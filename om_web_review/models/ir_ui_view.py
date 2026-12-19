import re

from lxml import etree

from odoo import fields, models

from .models import REVIEW_KEYS

REVIEW_VALID_ATTRIBUTES = {
    '__validate__',  # ir.ui.view implementation detail
    'class',
    'js_class',
    'string',
    'create',
    'edit',
    'delete',
    'title',
    'subtitle',
    'attachment',
    'done_domain',
}
REVIEW_FIELD_ATTRIBUTES = {
    'name', 'string', 'widget', 'options', 'editable', 'invisible', 'readonly', 'required', 'groups', 'help',
    'context', 'domain', 'class',
}
BOOLEAN_VALUES = ('0', '1', 'true', 'false', 'True', 'False')
HOTKEY = re.compile(r'^[a-z0-9]$')


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    type = fields.Selection(selection_add=[('review', "Review")])

    def _get_view_info(self):
        return {'review': {'icon': 'checklist'}} | super()._get_view_info()

    def _postprocess_tag_review(self, node, name_manager, node_info):
        # the fields named by attributes are read by the web client like the fields of the view
        for attribute in ('title', 'subtitle'):
            name = node.get(attribute)
            if name and name in name_manager.model._fields:
                name_manager.has_field(node, name, node_info)

    def _postprocess_access_rights(self, tree):
        # buttons changing the record are disabled for who cannot write it, the server would refuse anyway
        for review in tree.xpath('//review[@model_access_rights]'):
            if not self.env[review.get('model_access_rights')].has_access('write'):
                for button in review.iter('button'):
                    if button.get('access') != 'read':
                        button.set('disabled', '1')
        return super()._postprocess_access_rights(tree)

    def _validate_tag_review(self, node, name_manager, node_info):
        if not node_info['validate']:
            return
        model = name_manager.model
        self._review_check_attributes(node, REVIEW_VALID_ATTRIBUTES, self.env._("review view"))
        self._review_check_root(node, model)
        hotkeys = {}
        for child in node.iterchildren(tag=etree.Element):
            if child.tag == 'field':
                self._review_check_field(child, model)
            elif child.tag == 'button':
                self._review_check_button(child, hotkeys)
            else:
                self._raise_view_error(
                    self.env._("Review view children can only be field and button, got %s.", child.tag), child)

    def _review_check_root(self, node, model):
        env = self.env
        for attribute in ('title', 'subtitle'):
            name = node.get(attribute)
            if not name:
                continue
            field = model._fields.get(name)
            if not field or field.type in ('one2many', 'many2many', 'binary', 'html', 'json', 'properties'):
                self._raise_view_error(
                    env._("Attribute %(attribute)s must be a simple field of %(model)s, %(field)s is not.",
                          attribute=attribute, model=model._name, field=name), node)
        if node.get('attachment') and node.get('attachment') not in BOOLEAN_VALUES:
            self._raise_view_error(env._("Attribute attachment must be 0 or 1."), node)
        if node.get('done_domain'):
            try:
                model._review_done_domain_eval(node.get('done_domain')).validate(model)
            except (ValueError, TypeError, NameError, SyntaxError, KeyError) as error:
                self._raise_view_error(
                    env._("Attribute done_domain is not a valid domain of %(model)s: %(error)s",
                          model=model._name, error=error), node)

    def _review_check_attributes(self, node, valid, where):
        wrong = set(node.attrib) - set(valid)
        if wrong:
            self._raise_view_error(
                self.env._("Invalid attributes (%(invalid)s) in %(where)s. Attributes must be in (%(valid)s)",
                           invalid=', '.join(sorted(wrong)), where=where,
                           valid=', '.join(sorted(set(valid) - {'__validate__'}))), node)

    def _review_check_field(self, node, model):
        env = self.env
        self._review_check_attributes(node, REVIEW_FIELD_ATTRIBUTES, env._("review field"))
        if node.get('editable') and node.get('editable') not in BOOLEAN_VALUES:
            self._raise_view_error(env._("Attribute editable must be 0 or 1."), node)
        field = model._fields.get(node.get('name'))
        if field and field.type == 'one2many':
            self._raise_view_error(
                env._("A review view shows one record on a card: the lines of %s cannot be shown, "
                      "use a field summing them up.", field.name), node)

    def _review_check_button(self, node, hotkeys):
        env = self.env
        if node.get('special') or node.get('type') not in ('object', 'action'):
            self._raise_view_error(
                env._("Buttons of a review view must be of type object or action."), node)
        if node.get('access') and node.get('access') not in ('read', 'write'):
            self._raise_view_error(env._("Attribute access of a button must be read or write."), node)
        hotkey = node.get('hotkey')
        if not hotkey:
            return
        if not HOTKEY.match(hotkey):
            self._raise_view_error(
                env._("Hotkey %s must be one lowercase letter or digit.", hotkey), node)
        if hotkey in REVIEW_KEYS:
            self._raise_view_error(
                env._("Hotkey %(hotkey)s is used by the review view itself (%(keys)s are taken).",
                      hotkey=hotkey, keys=', '.join(sorted(REVIEW_KEYS))), node)
        if hotkey in hotkeys:
            self._raise_view_error(
                env._("Hotkey %(hotkey)s is given to two buttons: %(first)s and %(second)s.",
                      hotkey=hotkey, first=hotkeys[hotkey], second=node.get('string') or node.get('name')), node)
        hotkeys[hotkey] = node.get('string') or node.get('name')
