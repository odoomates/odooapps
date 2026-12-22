import base64
import copy
import datetime
import re
import time

import psycopg2

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.tools import consteq
from odoo.tools.misc import hmac as hmac_sign

from odoo.addons.om_ai.models.om_ai_tool import IMAGE_MIMETYPES, MAX_TEXT_CHARS, TEXT_MIMETYPES

from .om_mcp_model_access import FORBIDDEN_METHODS, FORBIDDEN_PREFIXES, METHOD_NAME
from .om_mcp_server import clean_error

# operation each built-in tool needs on its model
TOOL_OPERATIONS = {
    'create_records': 'create',
    'update_records': 'write',
    'delete_records': 'unlink',
    'post_message': 'write',
    'upload_attachment': 'write',
    'call_model_method': 'call',
}
# ready-made business tools: the model they work on and the permission they need
BUSINESS_TOOLS = {
    'confirm_quotation': ('sale.order', 'method'),
    'validate_delivery': ('stock.picking', 'method'),
    'post_invoice': ('account.move', 'method'),
    'register_payment': ('account.move', 'method'),
    'create_lead': ('crm.lead', 'create'),
    'create_task': ('project.task', 'create'),
}
DESTRUCTIVE_TOOLS = ('update_records', 'delete_records', 'call_model_method')
DRY_RUN_TOOLS = ('create_records', 'update_records', 'delete_records')
SECRET_FIELD = re.compile(r'passw|secret|api_?key|private_?key|access_?key|credential|(^|_)(token|otp|totp)(_|$)'
                          r'|^signup_url$', re.IGNORECASE)
TEXT_LIMIT = 2000
DRY_RUN_SCHEMA = {'type': 'boolean', 'description': 'true: return what the call would change without saving it'}
# arguments the MCP server adds to the built-in tools
MCP_PARAMETERS = {
    'create_records': {'dry_run': DRY_RUN_SCHEMA},
    'update_records': {'dry_run': DRY_RUN_SCHEMA},
    'delete_records': {'dry_run': DRY_RUN_SCHEMA},
    'read_attachment': {
        'uri': {'type': 'string', 'description': 'odoo://attachment/<id>, instead of attachment_id'},
        'format': {'type': 'string', 'enum': ['auto', 'link', 'blob'],
                   'description': 'auto (default): text, picture or the text of PDF and Office files, else a '
                                  'download link; link: only a download link valid for a limited time; blob: the '
                                  'file itself (small files only)'},
    },
}
ATTACHMENT_URI = re.compile(r'^odoo://attachment/(\d+)$')
DOCUMENT_MIMETYPES = (
    'application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    'application/vnd.oasis.opendocument.text',
    'application/vnd.oasis.opendocument.spreadsheet',
    'application/vnd.oasis.opendocument.presentation',
)
FILE_FORMATS = ('auto', 'link', 'blob')
LINK_SCOPE = 'om_ai_mcp.file'
LINK_HOURS_MAX = 1008  # 42 days
TEXT_FILE_MAX = 20 * 1024 * 1024
DOCUMENT_KB = 10240
# business methods that are a write: they need the write permission too
WRITE_METHODS = ('action_archive', 'action_unarchive', 'toggle_active', 'message_post', 'message_subscribe',
                 'message_unsubscribe')
WRITE_PREFIXES = ('activity_',)
# a dry run sends no mail, notification or invitation
DRY_RUN_CONTEXT = {
    'tracking_disable': True,
    'mail_notrack': True,
    'mail_create_nolog': True,
    'mail_create_nosubscribe': True,
    'mail_auto_subscribe_no_notify': True,
    'mail_notify_force_send': False,
    'no_reset_password': True,
}
MAX_RESULT_RECORDS = 50
MAX_DEPTH = 4


class OmAiTool(models.Model):
    _inherit = 'om.ai.tool'

    mcp_enabled = fields.Boolean(string='Available to MCP Clients', default=True,
                                 help='Offer this tool to AI apps connected through the MCP server.')
    mcp_company_ids = fields.Many2many('res.company', 'om_ai_tool_mcp_company_rel', 'tool_id', 'company_id',
                                       string='MCP Companies',
                                       help='Offer the tool to MCP clients only in these companies. Empty for all.')
    mcp_requires_model = fields.Char(string='Needs Model',
                                     help='Technical name of the model the tool works on: the tool is offered only '
                                          'when the app of that model is installed.')
    mcp_approval = fields.Boolean(string='Approve MCP Calls',
                                  help='The tool deletes or cancels records: when MCP deletions need an approval, its '
                                       'calls wait for an AI administrator too.')

    def _ai_mcp_context(self):
        return self.env.context.get('om_mcp_key_id') or self.env.context.get('om_mcp_grant_id')

    def _ai_check_operation(self, Model, operation):
        res = super()._ai_check_operation(Model, operation)
        if not self._ai_mcp_context():
            return res
        if operation != 'read' and self.env.context.get('om_mcp_read_only'):
            raise AccessError(_('This MCP key is read only.'))
        if not self.env['om.mcp.model.access']._allows(Model._name, operation):
            raise AccessError(_('MCP clients may not %(operation)s "%(model)s". An administrator can '
                                'allow it in AI > MCP Server > Model Permissions.',
                                operation=operation, model=Model._name))
        return res

    @api.model
    def _ai_batch_limit(self):
        if self._ai_mcp_context():
            return max(1, self.env['ir.config_parameter'].sudo().get_int('om_ai_mcp.batch_limit', 20))
        return super()._ai_batch_limit()

    # ------------------------------------------------------------------
    # Safer reads
    # ------------------------------------------------------------------
    def _ai_fields_info(self, Model):
        info = super()._ai_fields_info(Model)
        if not self._ai_mcp_context() or self.env['om.mcp.model.access']._allows_secret_fields(Model._name):
            return info
        return {name: value for name, value in info.items() if not SECRET_FIELD.search(name)}

    def _ai_text_limit(self):
        if not self._ai_mcp_context():
            return super()._ai_text_limit()
        if self.env.context.get('om_mcp_full_text'):
            return MAX_TEXT_CHARS
        limit = self.env['ir.config_parameter'].sudo().get_int('om_ai_mcp.text_limit', TEXT_LIMIT)
        return min(max(limit, 100), MAX_TEXT_CHARS)

    def _ai_note_truncated(self):
        return bool(self._ai_mcp_context()) or super()._ai_note_truncated()

    def _ai_tool_read_record(self, tool, model, record_id, fields=None):
        # the fields named by the AI come in full
        tools = self.with_context(om_mcp_full_text=True) if self._ai_mcp_context() and fields else self
        return super(OmAiTool, tools)._ai_tool_read_record(tool, model, record_id, fields=fields)

    # ------------------------------------------------------------------
    # MCP registry
    # ------------------------------------------------------------------
    def _mcp_operation(self):
        self.ensure_one()
        tool = self.sudo()
        if tool.server_action_id:
            return 'method'
        if tool.code in BUSINESS_TOOLS:
            return BUSINESS_TOOLS[tool.code][1]
        if tool.code in TOOL_OPERATIONS:
            return TOOL_OPERATIONS[tool.code]
        return 'read' if tool.read_only else 'method'

    @api.model
    def _mcp_get_tools(self, read_only=False):
        """Tools offered to the current MCP user: the tools of the registry the user
        may use, minus the write tools of read-only keys, the tools that no model
        permission allows and the tools of other companies or missing apps."""
        tools = self._get_available().sudo().filtered('mcp_enabled')
        if read_only:
            tools = tools.filtered('read_only')
        permissions = self.env['om.mcp.model.access']._get_permissions()
        company = self.env.company
        result = self.browse()
        for tool in tools:
            if tool.mcp_company_ids and company not in tool.mcp_company_ids:
                continue
            if tool.mcp_requires_model and tool.mcp_requires_model not in self.env:
                continue
            if tool._mcp_offered(permissions):
                result |= tool
        return result.with_env(self.env)

    def _mcp_offered(self, permissions):
        """Whether a model permission allows the tool."""
        self.ensure_one()
        tool = self.sudo()
        if tool.code == 'approval_status':
            return self.env['om.mcp.approval']._mcp_enabled()
        operation = tool._mcp_operation()
        if tool.code in BUSINESS_TOOLS:
            model_name = BUSINESS_TOOLS[tool.code][0]
            return model_name in self.env and operation in permissions.get(model_name, ())
        if tool.server_action_id:
            model_name = tool.server_action_id.model_id.model
            return not model_name or 'method' in permissions.get(model_name, ())
        if operation == 'read':
            return True
        models_allowed = [name for name, ops in permissions.items() if operation in ops]
        if tool.model_ids:
            models_allowed = [name for name in models_allowed if name in tool.model_ids.mapped('model')]
        return bool(models_allowed)

    def _get_parameters(self):
        schema = super()._get_parameters()
        extra = MCP_PARAMETERS.get(self.sudo().code) if self._ai_mcp_context() else None
        if extra:
            schema = copy.deepcopy(schema)
            schema.setdefault('properties', {}).update(extra)
            if 'uri' in extra:
                # read_attachment: the id or the URI
                schema['required'] = [name for name in schema.get('required') or [] if name != 'attachment_id']
        return schema

    def _mcp_spec(self, protocol_version):
        """Tool definitions in the MCP format."""
        result = []
        for tool in self.sudo():
            schema = tool.with_env(self.env)._get_parameters()
            schema.setdefault('type', 'object')
            spec = {
                'name': tool.code,
                'description': tool.description,
                'inputSchema': schema,
            }
            if protocol_version >= '2025-03-26':
                spec['annotations'] = {
                    'title': tool.name,
                    'readOnlyHint': bool(tool.read_only),
                    'destructiveHint': not tool.read_only and (
                        tool.code in DESTRUCTIVE_TOOLS or bool(tool.server_action_id)),
                    'idempotentHint': bool(tool.read_only),
                    'openWorldHint': False,
                }
            if protocol_version >= '2025-06-18':
                spec['title'] = tool.name
            result.append(spec)
        return result

    # ------------------------------------------------------------------
    # Execution: dry run, approval, errors
    # ------------------------------------------------------------------
    def _mcp_execute(self, arguments):
        """Run the tool as the current user. Return (status, result); a call that
        fails changes nothing."""
        self.ensure_one()
        tool = self.sudo()
        if not hasattr(type(self), tool.method) or not tool.method.startswith('_ai_tool_'):
            return 'tool_error', {'error': 'Unknown tool method.'}
        arguments = dict(arguments)
        dry_run = bool(arguments.pop('dry_run', False)) if tool.code in DRY_RUN_TOOLS else False
        if dry_run:
            return self._mcp_dry_run(tool, arguments)
        try:
            pending = self._mcp_approval_needed(tool, arguments)
            if pending:
                return 'pending', pending
            with self.env.cr.savepoint():
                result = getattr(self.with_env(self.env), tool.method)(tool, **arguments)
            return 'success', result
        except AccessError as error:
            return 'denied', {'error': clean_error(error)}
        except (MissingError, UserError, ValidationError, ValueError, TypeError, KeyError) as error:
            return 'tool_error', {'error': clean_error(error)}
        except psycopg2.IntegrityError as error:
            return 'tool_error', {'error': clean_error(self._ai_integrity_message(error))}

    def _mcp_dry_run(self, tool, arguments):
        """Run the call and undo it. No mail, notification or invitation is
        sent, and what would run after the commit (sending mails, calling
        webhooks, notifying browsers) is dropped. What the call itself does
        outside the database is not undone: see the README."""
        runner = self.with_context(om_mcp_dry_run=True, **DRY_RUN_CONTEXT)
        postcommit = self.env.cr.postcommit
        callbacks = len(postcommit._funcs)
        data = {key: copy.copy(value) for key, value in postcommit.data.items()}
        try:
            with self.env.cr.savepoint() as savepoint:
                result = getattr(runner, tool.method)(tool, **arguments)
                # constraints and computed values, then nothing is kept
                self.env.flush_all()
                savepoint.close(rollback=True)
            return 'success', dict(result, dry_run=True,
                                   note=_('Nothing was saved: this is what the call would do.'))
        except AccessError as error:
            return 'denied', {'error': clean_error(error)}
        except (MissingError, UserError, ValidationError, ValueError, TypeError, KeyError) as error:
            return 'tool_error', {'error': clean_error(error)}
        except psycopg2.IntegrityError as error:
            return 'tool_error', {'error': clean_error(self._ai_integrity_message(error))}
        finally:
            self._mcp_drop_callbacks(postcommit, callbacks, data)

    @staticmethod
    def _mcp_drop_callbacks(callbacks, count, data):
        """Forget the after-commit work added since the queue held ``count``
        functions and ``data``."""
        while len(callbacks._funcs) > count:
            callbacks._funcs.pop()
        callbacks.data.clear()
        callbacks.data.update(data)

    def _mcp_approval_needed(self, tool, arguments):
        """When the call must wait for a manager: the answer for the client."""
        if not self._ai_mcp_context() or self.env.context.get('om_mcp_approved') or tool.read_only:
            return None
        reason = self.env['om.mcp.approval']._mcp_reason(tool, arguments)
        if not reason:
            return None
        # the call must be one the user may make before a manager sees it
        model_name = arguments.get('model')
        if isinstance(model_name, str):
            operation = tool._mcp_operation()
            Model = self._ai_get_model(tool, model_name, 'method' if operation == 'call' else operation)
            if arguments.get('record_ids'):
                self._ai_browse(Model, arguments['record_ids'], 'read')
        approval = self.env['om.mcp.approval'].sudo()._mcp_request(tool, arguments, reason)
        return {
            'status': 'pending_approval',
            'approval_id': approval.id,
            'message': _('This call waits for the approval of a manager in Odoo (request %(name)s). '
                         'Ask again later with approval_status.', name=approval.name),
        }

    # ------------------------------------------------------------------
    # Dry run of the record tools
    # ------------------------------------------------------------------
    def _ai_tool_create_records(self, tool, model, records=None, values=None):
        result = super()._ai_tool_create_records(tool, model, records=records, values=values)
        if not self.env.context.get('om_mcp_dry_run'):
            return result
        Model = self.env[model.strip()]
        info = self._ai_fields_info(Model)
        rows = records if isinstance(records, list) else [records or values]
        names = list(dict.fromkeys(name for row in rows if isinstance(row, dict) for name in row if name in info))
        created = Model.browse([item['id'] for item in result['created']])
        would = [dict(row, id=False) for row in self._ai_format(created, names)]
        return {'model': result['model'], 'would_create': would}

    def _ai_tool_update_records(self, tool, model, record_ids, values):
        if not self.env.context.get('om_mcp_dry_run') or not isinstance(values, dict):
            return super()._ai_tool_update_records(tool, model, record_ids, values)
        Model = self._ai_get_model(tool, model, 'write')
        records = self._ai_browse(Model, record_ids, 'write')
        info = self._ai_fields_info(Model)
        names = [name for name in values if name in info]
        before = {row['id']: row for row in self._ai_format(records, names)}
        result = super()._ai_tool_update_records(tool, model, record_ids, values)
        self.env.flush_all()
        changes = []
        for row in self._ai_format(records, names):
            old = before[row['id']]
            changed = {name: {'old': old[name], 'new': row[name]} for name in names if old[name] != row[name]}
            changes.append({'id': row['id'], 'display_name': row['display_name'], 'changes': changed})
        return {'model': result['model'], 'would_update': changes}

    def _ai_tool_delete_records(self, tool, model, record_ids):
        result = super()._ai_tool_delete_records(tool, model, record_ids)
        if not self.env.context.get('om_mcp_dry_run'):
            return result
        return {'model': result['model'], 'would_delete': result['deleted']}

    # ------------------------------------------------------------------
    # Approvals
    # ------------------------------------------------------------------
    def _ai_tool_approval_status(self, tool, approval_id):
        approval = self.env['om.mcp.approval'].browse(int(approval_id)).exists()
        if not approval:
            raise MissingError(_('Approval request %s not found.', approval_id))
        approval.check_access_rights('read')
        approval.check_access_rule('read')
        return approval._mcp_status()

    # files
    def _ai_attachment_info(self, attachment):
        info = super()._ai_attachment_info(attachment)
        if self._ai_mcp_context():
            info['uri'] = 'odoo://attachment/%s' % attachment.id
        return info

    def _ai_tool_read_attachment(self, tool, attachment_id=None, *, uri=None, **options):
        if not self._ai_mcp_context():
            return super()._ai_tool_read_attachment(tool, attachment_id)
        mode = options.pop('format', None) or 'auto'
        if options:
            raise TypeError(_('Unknown arguments: %s', ', '.join(options)))
        if mode not in FILE_FORMATS:
            raise ValueError(_('format must be one of %s.', ', '.join(FILE_FORMATS)))
        attachment = self._mcp_find_attachment(tool, attachment_id, uri)
        result = self._ai_attachment_info(attachment)
        if attachment.type == 'url':
            result['url'] = attachment.url
            return result
        if mode == 'link':
            return self._mcp_file_link(attachment, result)
        if mode == 'blob':
            return self._mcp_file_blob(attachment, result)
        return self._mcp_file_auto(attachment, result)

    def _mcp_find_attachment(self, tool, attachment_id, uri):
        if uri:
            match = ATTACHMENT_URI.match(str(uri))
            if not match:
                raise ValueError(_('uri must look like odoo://attachment/<id>.'))
            attachment_id = match.group(1)
        if not attachment_id:
            raise ValueError(_('Give attachment_id or uri.'))
        attachment = self.env['ir.attachment'].browse(int(attachment_id)).exists()
        if not attachment:
            raise MissingError(_('Attachment %s not found.', attachment_id))
        attachment.check_access_rights('read')
        attachment.check_access_rule('read')
        attachment.check('read')  # the record the file belongs to
        if attachment.res_model:
            self._ai_get_model(tool, attachment.res_model)
        return attachment

    @staticmethod
    def _mcp_mimetype(attachment):
        return (attachment.mimetype or 'application/octet-stream').split(';')[0].strip()

    def _mcp_file_auto(self, attachment, result):
        mimetype = self._mcp_mimetype(attachment)
        size = attachment.file_size or 0
        if mimetype in IMAGE_MIMETYPES:
            if size > self._ai_attachment_limit():
                return self._mcp_file_link(attachment, result, _(
                    'The picture is larger than the limit of %s KB: download it with the link.',
                    self._ai_attachment_limit() // 1024))
            result['image'] = {'mime_type': mimetype, 'data': base64.b64encode(bytes(attachment.raw or b'')).decode()}
            return result
        if (mimetype.startswith('text/') or mimetype in TEXT_MIMETYPES) and size <= TEXT_FILE_MAX:
            text = bytes(attachment.raw or b'').decode('utf-8', errors='replace')
        elif mimetype in DOCUMENT_MIMETYPES:
            text = self._mcp_document_text(attachment)
            if not text:
                return self._mcp_file_link(attachment, result, self._mcp_no_text_note(attachment))
        else:
            return self._mcp_file_link(attachment, result, _(
                'This file (%s) has no text to show: download it with the link.', mimetype))
        result['text'] = text[:MAX_TEXT_CHARS]
        result['truncated'] = len(text) > MAX_TEXT_CHARS
        if result['truncated']:
            self._mcp_file_link(attachment, result, _(
                'The text is cut at %s characters: download the whole file with the link.', MAX_TEXT_CHARS))
        return result

    def _mcp_indexation(self):
        """Whether PDF and Office files can be read (attachment_indexation)."""
        return hasattr(type(self.env['ir.attachment']), '_index_pdf')

    def _mcp_no_text_note(self, attachment=None):
        if attachment and self._mcp_indexation() and not attachment.index_content and \
                (attachment.file_size or 0) > self._mcp_document_limit():
            return _('The file is larger than the limit of %s KB for reading its text: download it with the '
                     'link.', self._mcp_document_limit() // 1024)
        if not self._mcp_indexation():
            return _('The text of PDF and Office files is read when the Attachments List and Document '
                     'Indexation app (attachment_indexation) is installed: download the file with the link.')
        return _('No text could be read from this file (a scan, or a PDF reader is missing on the '
                 'server): download it with the link.')

    def _mcp_document_limit(self):
        """Largest PDF or Office file (bytes) whose text is read during a call."""
        return max(1, self.env['ir.config_parameter'].sudo().get_int('om_ai_mcp.document_kb', DOCUMENT_KB)) * 1024

    def _mcp_document_text(self, attachment):
        if not self._mcp_indexation():
            return ''
        text = attachment.index_content
        if not text and (attachment.file_size or 0) > self._mcp_document_limit():
            # reading the text of a large file would hold the request too long
            return ''

        if not text:
            try:
                text = attachment._index(attachment.raw, attachment.mimetype)
            except Exception:  # a file that cannot be read gives its link
                text = ''
        return text or ''

    def _mcp_file_blob(self, attachment, result):
        limit = self._ai_attachment_limit()
        if (attachment.file_size or 0) > limit:
            raise ValueError(_('The file is larger than the limit of %s KB: use format link.',
                               limit // 1024))
        result['blob'] = {'mime_type': self._mcp_mimetype(attachment),
                          'data': base64.b64encode(bytes(attachment.raw or b'')).decode()}
        return result

    # ------------------------------------------------------------------
    # Download links
    # ------------------------------------------------------------------
    def _mcp_link_hours(self):
        hours = self.env['ir.config_parameter'].sudo().get_int('om_ai_mcp.link_hours', 1)
        return min(max(hours, 1), LINK_HOURS_MAX)

    def _mcp_link_signature(self, attachment_id, user_id, expires):
        return hmac_sign(self.env(su=True), LINK_SCOPE, (int(attachment_id), int(user_id), int(expires)))

    def _mcp_check_link(self, attachment_id, user_id, expires, signature):
        """Whether a download link is genuine and still valid."""
        if int(expires) < time.time():
            return False
        return consteq(str(signature or ''), self._mcp_link_signature(attachment_id, user_id, expires))

    def _mcp_file_link(self, attachment, result, note=None):
        """A link that downloads the file without signing in, for a limited time,
        with the rights of the user who asked for it."""
        expires = int(time.time()) + self._mcp_link_hours() * 3600
        signature = self._mcp_link_signature(attachment.id, self.env.uid, expires)
        result['url'] = '%s/mcp/file/%s/%s/%s/%s' % (self.get_base_url().rstrip('/'), attachment.id, self.env.uid,
                                                    expires, signature)
        result['url_expires'] = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(expires))
        if note:
            result['note'] = note
        return result

    # business methods and tools
    # ------------------------------------------------------------------
    # call_model_method
    # ------------------------------------------------------------------
    def _mcp_public_method(self, Model, name):
        """The method AI apps may call, or an AccessError."""
        refused = AccessError(_('The method "%(method)s" of %(model)s may not be called by AI apps.',
                                method=name, model=Model._name))
        if not METHOD_NAME.match(name) or name in FORBIDDEN_METHODS or name.startswith(FORBIDDEN_PREFIXES):
            raise refused
        if name not in self.env['om.mcp.model.access']._allowed_methods(Model._name):
            raise AccessError(_('The method "%(method)s" of %(model)s is not allowed for AI apps. An '
                                'administrator can list it in AI > MCP Server > Model Permissions.',
                                method=name, model=Model._name))
        cls = type(Model)
        method = getattr(cls, name, None)
        if not callable(method) or method == getattr(Model, name, None):
            # missing, or a class or static method
            raise refused
        if any(getattr(getattr(parent, name, None), '_api_private', False) for parent in cls.mro()):
            raise refused
        return name

    def _ai_tool_call_model_method(self, tool, model, method, record_ids=None, args=None, kwargs=None):
        # _() reads the locals named context and kwargs of its caller: keep the client's values out of them
        return self._mcp_call_model_method(tool, model, method, record_ids, args, kwargs)

    def _mcp_call_model_method(self, tool, model, method, record_ids, method_args, method_kwargs):
        Model = self._ai_get_model(tool, model, 'method')
        name = self._mcp_public_method(Model, str(method or '').strip())
        if name in WRITE_METHODS or name.startswith(WRITE_PREFIXES):
            self._ai_get_model(tool, model, 'write')
        if method_args is not None and not isinstance(method_args, list):
            raise ValueError(_('args must be a list.'))
        if method_kwargs is not None and not isinstance(method_kwargs, dict):
            raise ValueError(_('kwargs must be an object.'))
        if method_kwargs and 'context' in method_kwargs:
            # the context decides companies, rights checks and more: not for AI apps
            raise ValueError(_('kwargs may not hold a context.'))
        target = self._ai_browse(Model, record_ids, 'write') if record_ids else Model
        result = getattr(target, name)(*(method_args or []), **(method_kwargs or {}))
        return {'model': Model._name, 'method': name, 'record_ids': target.ids, 'result': self._mcp_jsonable(result)}

    def _mcp_jsonable(self, value, depth=0):
        """A method result the client can read: records as ids and names, actions
        as their type and name."""
        if isinstance(value, models.BaseModel):
            return [{'id': record.id, 'display_name': record.display_name} for record in value[:MAX_RESULT_RECORDS]]
        if isinstance(value, (datetime.date, datetime.datetime)):
            return value.isoformat()
        if isinstance(value, bytes):
            return _('(binary data)')
        if value is None or isinstance(value, (bool, int, float, str)):
            return value
        if depth >= MAX_DEPTH:
            return str(value)
        if isinstance(value, dict):
            if str(value.get('type') or '').startswith('ir.actions'):
                keys = ('type', 'name', 'res_model', 'res_id', 'url', 'tag')
                return {'action': {key: self._mcp_jsonable(value[key], depth + 1) for key in keys if value.get(key)}}
            return {str(key): self._mcp_jsonable(item, depth + 1) for key, item in value.items()}
        if isinstance(value, (list, tuple, set)):
            return [self._mcp_jsonable(item, depth + 1) for item in list(value)[:MAX_RESULT_RECORDS]]
        return str(value)

    # ------------------------------------------------------------------
    # Ready-made business tools
    # ------------------------------------------------------------------
    def _mcp_business_records(self, tool, model_name, record_ids, operation='method'):
        if model_name not in self.env:
            raise UserError(_('The app of "%s" is not installed.', model_name))
        Model = self._ai_get_model(tool, model_name, operation)
        return self._ai_browse(Model, record_ids, 'write')

    def _mcp_summary(self, records, *names):
        rows = []
        for record in records:
            row = {'id': record.id, 'display_name': self._ai_display_name(record)}
            for name in names:
                value = record[name]
                row[name] = self._ai_display_name(value) if isinstance(value, models.BaseModel) else value
            rows.append(row)
        return rows

    def _ai_tool_confirm_quotation(self, tool, order_ids):
        orders = self._mcp_business_records(tool, 'sale.order', order_ids)
        done = orders.filtered(lambda order: order.state not in ('draft', 'sent'))
        if done:
            raise UserError(_('Only quotations can be confirmed: %s is not one.',
                              ', '.join(done.mapped('display_name'))))
        orders.action_confirm()
        return {'confirmed': self._mcp_summary(orders, 'state')}

    def _ai_tool_validate_delivery(self, tool, picking_id):
        picking = self._mcp_business_records(tool, 'stock.picking', [picking_id])
        if picking.state in ('done', 'cancel'):
            raise UserError(_('The transfer %s is already done or cancelled.', picking.display_name))
        if picking._check_immediate():
            # nothing is done yet: the reserved quantities are the ones validated
            picking.move_ids._set_quantities_to_reservation()
        result = picking.with_context(skip_immediate=True).button_validate()
        if isinstance(result, dict):
            # Odoo asks a question (backorder, missing quantities...): a person answers it
            raise UserError(_('Odoo needs a decision to validate %(transfer)s (%(question)s): open the '
                              'transfer in Odoo.', transfer=picking.display_name,
                              question=result.get('name') or result.get('res_model') or ''))
        return {'validated': self._mcp_summary(picking, 'state')}

    def _ai_tool_post_invoice(self, tool, invoice_ids):
        moves = self._mcp_business_records(tool, 'account.move', invoice_ids)
        if moves.filtered(lambda move: move.state != 'draft'):
            raise UserError(_('Only draft invoices and bills can be posted.'))
        moves.action_post()
        return {'posted': self._mcp_summary(moves, 'state')}

    def _ai_tool_register_payment(self, tool, invoice_id, amount=None, journal=None, payment_date=None):
        move = self._mcp_business_records(tool, 'account.move', [invoice_id])
        if move.state != 'posted' or move.payment_state in ('paid', 'in_payment', 'reversed'):
            raise UserError(_('%s is not a posted invoice or bill waiting for a payment.',
                              move.display_name))
        values = {}
        if amount not in (None, False, ''):
            values['amount'] = float(amount)
        if journal:
            values['journal_id'] = self._ai_relation_id('account.journal', journal)
        if payment_date:
            values['payment_date'] = fields.Date.to_date(payment_date)
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids, dont_redirect_to_payments=True).create(values)
        wizard.action_create_payments()
        return {'invoice': self._mcp_summary(move, 'payment_state', 'amount_residual')}

    def _ai_tool_create_lead(self, tool, name, contact=None, email=None, phone=None, expected_revenue=None,
                             description=None):
        if 'crm.lead' not in self.env:
            raise UserError(_('The CRM app is not installed.'))
        Lead = self._ai_get_model(tool, 'crm.lead', 'create')
        values = {'name': name, 'contact_name': contact, 'email_from': email, 'phone': phone,
                  'expected_revenue': expected_revenue, 'description': description}
        lead = Lead.create(self._ai_values(Lead, {key: value for key, value in values.items() if value}))
        return {'created': self._mcp_summary(lead, 'type')}

    def _ai_tool_create_task(self, tool, name, project, assignee=None, deadline=None, description=None):
        if 'project.task' not in self.env:
            raise UserError(_('The Project app is not installed.'))
        Task = self._ai_get_model(tool, 'project.task', 'create')
        values = {'name': name, 'project_id': project, 'date_deadline': deadline, 'description': description}
        if assignee:
            values['user_ids'] = [assignee]
        task = Task.create(self._ai_values(Task, {key: value for key, value in values.items() if value}))
        return {'created': self._mcp_summary(task, 'stage_id')}
