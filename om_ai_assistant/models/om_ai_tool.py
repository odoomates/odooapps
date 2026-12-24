import copy
import json

from odoo import models
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.fields import Domain
from odoo.tools import html2plaintext

from odoo.addons.om_ai.models.om_ai_tool import DOMAIN_METHODS, SECRET_FIELD

MAX_SCREEN_IDS = 2000
MAX_SCREEN_FIELDS = 80
MAX_MESSAGE_CHARS = 2000
SCREEN_TEXT_LIMIT = 4000
# what the helpers raise when something is out of reach
SCREEN_ERRORS = (AccessError, MissingError, UserError, ValueError, TypeError, KeyError)


class OmAiTool(models.Model):
    """What the user has on the screen, read for the AI with the same checks as
    the tools: the rights of the user, then the privacy rules."""
    _inherit = 'om.ai.tool'

    # ------------------------------------------------------------------
    # The screen
    # ------------------------------------------------------------------
    def _ai_screen_clean(self, screen):
        """Keep only what is expected of a screen sent by the browser."""
        if not isinstance(screen, dict) or not isinstance(screen.get('model'), str):
            return None
        if screen.get('type') == 'form':
            res_id = screen.get('res_id')
            if not isinstance(res_id, int) or isinstance(res_id, bool) or res_id <= 0:
                return None
            names = screen.get('fields')
            names = [name for name in names if isinstance(name, str)] if isinstance(names, list) else []
            return {'type': 'form', 'model': screen['model'], 'res_id': res_id, 'fields': names[:MAX_SCREEN_FIELDS]}
        if screen.get('type') != 'list':
            return None
        ids = screen.get('ids')
        ids = [res_id for res_id in ids if isinstance(res_id, int)] if isinstance(ids, list) else []
        domain = screen.get('domain')
        return {
            'type': 'list',
            'model': screen['model'],
            'domain': domain if isinstance(domain, list) else [],
            'ids': ids[:MAX_SCREEN_IDS],
            'archived': bool(screen.get('archived')),
        }

    def _ai_screen_tool(self, screen):
        """The tool whose rules open the screen: an administrator may have
        limited it to some models or groups."""
        if not self.env.company.sudo().om_ai_assistant_tools:
            raise AccessError(self.env._('Looking up records is turned off in the AI settings.'))
        code = 'read_record' if screen['type'] == 'form' else 'search_records'
        tool = self._get_available(codes=[code], read_only=True)
        if not tool:
            raise AccessError(self.env._('The AI may not look up records for you.'))
        return tool

    def _ai_screen_open(self, screen):
        """(tool, records or model): the record of a form, the model of a list."""
        tool = self._ai_screen_tool(screen)
        Model = tool._ai_get_model(tool, screen['model'])
        if screen['type'] == 'form':
            return tool, tool._ai_browse(Model, [screen['res_id']])
        return tool, Model

    def _ai_screen_domain(self, Model, screen):
        """The records of a list: its filter, or the rows the user ticked."""
        domain = Domain(screen['domain'])
        if screen['ids']:
            domain &= Domain('id', 'in', screen['ids'])
        if screen['archived'] and Model._active_name:
            domain &= Domain(Model._active_name, 'in', [True, False])
        domain.validate(Model)
        return domain

    def _ai_model_label(self, model_name):
        return self.env['ir.model'].sudo()._get(model_name).name or model_name

    def _ai_screen_info(self, screen):
        """What the chip shows: the text shared with the AI, or why nothing is."""
        screen = self._ai_screen_clean(screen)
        if not screen:
            return {'allowed': False, 'reason': self.env._('There is nothing to share on this screen.')}
        try:
            tool, records = self._ai_screen_open(screen)
            label = self._ai_model_label(screen['model'])
            if screen['type'] == 'form':
                return {'allowed': True, 'type': 'form', 'model_label': label, 'name': tool._ai_display_name(records)}
            domain = tool._ai_screen_domain(records, screen)
            scope = tool._ai_scope(records)
            count = records.search_count(domain if scope is None else domain & scope)
        except SCREEN_ERRORS as error:
            reason = str(error.args[0] if error.args else error)
            if '\n' in reason:
                # the message of the record rules is a page long
                reason = self.env._('You may not read this with your access rights and the active companies.')
            return {'allowed': False, 'reason': reason}
        name = self.env._('%s selected', count) if screen['ids'] else self.env._('%s records', count)
        return {'allowed': True, 'type': 'list', 'model_label': label, 'name': name, 'count': count,
                'selected': bool(screen['ids'])}

    def _ai_screen_data(self, screen, messages=0):
        """The screen for the AI: the saved values of the form and its last
        messages, or the number of records of the list."""
        tool, records = self._ai_screen_open(screen)
        data = {'screen': screen['type'], 'model': screen['model'], 'model_name': self._ai_model_label(screen['model'])}
        if screen['type'] == 'list':
            domain = tool._ai_screen_domain(records, screen)
            scope = tool._ai_scope(records)
            data['records'] = records.search_count(domain if scope is None else domain & scope)
            data['shown'] = 'the rows the user selected' if screen['ids'] else 'the list as the user filtered it'
            return data
        data['record_id'] = records.id
        data.update(tool._ai_screen_values(records, screen['fields']))
        if messages:
            data['last_messages'] = tool._ai_screen_messages(tool, records, messages)
        return data

    def _ai_screen_values(self, record, names):
        """Values of the fields of the form with their labels, and the empty ones."""
        info = self._ai_fields_info(record)
        on_form = [name for name in names if name in info]
        names = [name for name in dict.fromkeys([*self._ai_pick_fields(record, None), *on_form])
                 if name != 'display_name' and not SECRET_FIELD.search(name)]
        row = self.with_context(om_ai_text_limit=SCREEN_TEXT_LIMIT)._ai_format(record, names)[0]
        values, empty = {}, []
        for name in names:
            if name not in row:
                continue
            value = row[name]
            ftype = info[name]['type']
            if ftype == 'html' and value:
                value = html2plaintext(value).strip()
            if ftype != 'boolean' and (value is None or value is False or value == '' or (
                    isinstance(value, dict) and not value.get('count'))):
                if name in on_form or not on_form:
                    empty.append('%s (%s)' % (info[name]['string'], name))
                continue
            values[name] = {'label': info[name]['string'], 'value': value}
        return {'name': row['display_name'], 'values': values, 'empty_fields': empty}

    def _ai_screen_messages(self, tool, record, limit):
        """The last messages and notes of a record the AI may see."""
        if 'message_ids' not in record._fields:
            return []
        try:
            Message = self._ai_get_model(tool, 'mail.message')
        except SCREEN_ERRORS:
            return []
        domain = Domain('model', '=', record._name) & Domain('res_id', '=', record.id) & Domain(
            'message_type', 'in', ('email', 'comment', 'email_outgoing'))
        scope = self._ai_scope(Message)
        messages = Message.search(domain if scope is None else domain & scope, limit=limit, order='id desc')
        info = self._ai_fields_info(Message)
        names = [name for name in ('date', 'author_id', 'subject', 'body') if name in info]
        rows = self.with_context(om_ai_text_limit=20 * MAX_MESSAGE_CHARS)._ai_format(messages, names)
        result = []
        for message, row in zip(messages, rows, strict=True):
            body = html2plaintext(row.get('body') or '').strip()
            if not body:
                continue
            origin = message.sudo()
            result.append({
                'date': row.get('date'),
                'from': row.get('author_id') or 'unknown',
                'kind': 'internal note' if origin.is_internal or origin.subtype_id.internal else 'message',
                'written_by': 'our company' if origin.author_id and not origin.author_id.partner_share else 'outside',
                'subject': row.get('subject') or None,
                'text': body[:MAX_MESSAGE_CHARS],
            })
        return result[::-1]

    @staticmethod
    def _ai_fenced(data):
        """Data between two marks that no text inside it can close."""
        text = json.dumps(data, ensure_ascii=False, default=str).replace('<', '\\u003c').replace('>', '\\u003e')
        return '<odoo_data>\n%s\n</odoo_data>' % text

    # ------------------------------------------------------------------
    # The built-in tools on the list of the screen
    # ------------------------------------------------------------------
    def _get_parameters(self):
        schema = super()._get_parameters()
        screen = self.env.context.get('om_ai_screen')
        properties = schema.get('properties') or {}
        if screen and self.sudo().method in DOMAIN_METHODS and 'filters' in properties:
            filters = copy.deepcopy(properties['filters'])
            filters.setdefault('items', {}).setdefault('properties', {})['on_screen'] = {
                'type': 'boolean',
                'description': '{"on_screen": true} alone in a condition: only the %s records the user has on the '
                               'screen.' % screen['model'],
            }
            properties['filters'] = filters
        return schema

    def _ai_domain_item(self, Model, item, depth, counter):
        screen = self.env.context.get('om_ai_screen')
        if screen and isinstance(item, dict) and 'on_screen' in item:
            if len(item) != 1 or Model._name != screen['model']:
                raise ValueError(self.env._('"on_screen" stands alone in a condition and is for %s only.',
                                            screen['model']))
            return self._ai_screen_domain(Model, screen)
        return super()._ai_domain_item(Model, item, depth, counter)

    def _ai_text_limit(self):
        return self.env.context.get('om_ai_text_limit') or super()._ai_text_limit()
