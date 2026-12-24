import json
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

RECORD_LISTS = ('record_ids', 'records', 'order_ids', 'invoice_ids')
# business methods that delete or cancel, by their name
DESTRUCTIVE_METHOD = re.compile(r'(^|_)(unlink|delete|remove|cancel|purge)(_|$)')
# python code of a server action that deletes or cancels
DESTRUCTIVE_CODE = re.compile(r'unlink|delete|cancel|purge', re.IGNORECASE)


class OmMcpApproval(models.Model):
    """A call of an AI app that waits for a manager: deletions and changes of
    many records, when the settings ask for it. Once approved it runs with the
    rights of the user who made it."""
    _name = 'om.mcp.approval'
    _description = 'MCP Approval Request'
    _order = 'id desc'

    name = fields.Char(compute='_compute_name', string='Request')
    user_id = fields.Many2one('res.users', required=True, readonly=True, index=True,
                              ondelete='cascade')
    company_id = fields.Many2one('res.company', readonly=True, ondelete='cascade')
    tool_id = fields.Many2one('om.ai.tool', readonly=True, ondelete='cascade')
    tool_code = fields.Char(string='Tool Name', readonly=True)
    model = fields.Char(readonly=True)
    record_count = fields.Integer(string='Records', readonly=True)
    reason = fields.Selection([('delete', 'Deletion or Cancellation'), ('batch', 'Many records')], readonly=True,
                              required=True)
    arguments = fields.Text(readonly=True)
    key_id = fields.Integer(string='Key ID', readonly=True)
    key_name = fields.Char(string='Key', readonly=True)
    grant_id = fields.Many2one('om.mcp.oauth.grant', string='Connected App', readonly=True, ondelete='cascade')
    state = fields.Selection([
        ('pending', 'Waiting'),
        ('done', 'Done'),
        ('failed', 'Failed'),
        ('refused', 'Refused'),
    ], default='pending', required=True, readonly=True, index=True)
    result = fields.Text(readonly=True)
    decided_by = fields.Many2one('res.users', readonly=True, ondelete='set null')
    decided_on = fields.Datetime(readonly=True)

    def _compute_name(self):
        for approval in self:
            approval.name = 'MCP/%s' % (approval.id or '')

    # ------------------------------------------------------------------
    # Requests
    # ------------------------------------------------------------------
    @api.model
    def _mcp_enabled(self):
        params = self.env['ir.config_parameter'].sudo()
        return params.get_bool('om_ai_mcp.approval_delete') or params.get_int('om_ai_mcp.approval_batch', 0) > 0

    @api.model
    def _mcp_record_count(self, arguments):
        return max([len(arguments[key]) for key in RECORD_LISTS if isinstance(arguments.get(key), list)] or [0])

    @api.model
    def _mcp_reason(self, tool, arguments):
        """Why the call waits for a manager, or None."""
        params = self.env['ir.config_parameter'].sudo()
        if params.get_bool('om_ai_mcp.approval_delete') and self._mcp_deletes(tool, arguments):
            return 'delete'
        limit = params.get_int('om_ai_mcp.approval_batch', 0)
        if limit > 0 and self._mcp_record_count(arguments) > limit:
            return 'batch'
        return None

    @api.model
    def _mcp_deletes(self, tool, arguments):
        """Whether the call deletes or cancels records: delete_records, lines
        removed by update_records, business methods and tools that delete or
        cancel, and the methods and tools an administrator marked."""
        tool = tool.sudo()
        if tool.code == 'delete_records' or tool.mcp_approval:
            return True
        model_name = arguments.get('model')
        if tool.code == 'update_records' and isinstance(model_name, str) and model_name in self.env:
            values = arguments.get('values')
            fields_map = self.env[model_name]._fields
            return isinstance(values, dict) and any(
                name in fields_map and fields_map[name].type == 'one2many' and value in (False, None)
                for name, value in values.items())
        if tool.code == 'call_model_method' and isinstance(model_name, str):
            method = str(arguments.get('method') or '').strip()
            return bool(DESTRUCTIVE_METHOD.search(method)) or \
                method in self.env['om.mcp.model.access']._approval_methods(model_name)
        if tool.server_action_id:
            return self._mcp_action_deletes(tool.server_action_id)
        return False

    @api.model
    def _mcp_action_deletes(self, action, depth=0):
        if depth > 5:
            return True
        if action.state == 'code' and DESTRUCTIVE_CODE.search(action.code or ''):
            return True
        return any(self._mcp_action_deletes(child, depth + 1) for child in action.child_ids)

    @api.model
    def _mcp_request(self, tool, arguments, reason):
        context = self.env.context
        key_id = context.get('om_mcp_key_id') or 0
        key = self.env['res.users.apikeys'].sudo().browse(key_id).exists() if key_id else None
        return self.sudo().create({
            'user_id': self.env.uid,
            'company_id': self.env.company.id,
            'tool_id': tool.id,
            'tool_code': tool.code,
            'model': arguments.get('model') if isinstance(arguments.get('model'), str) else False,
            'record_count': self._mcp_record_count(arguments),
            'reason': reason,
            'arguments': json.dumps(arguments, ensure_ascii=False, default=str),
            'key_id': key_id,
            'key_name': key.name if key else False,
            'grant_id': context.get('om_mcp_grant_id') or False,
        })

    def _mcp_status(self):
        self.ensure_one()
        status = {'approval_id': self.id, 'request': self.name, 'tool': self.tool_code, 'state': self.state}
        if self.decided_on:
            status['decided_on'] = fields.Datetime.to_string(self.decided_on)
        if self.result:
            try:
                status['result'] = json.loads(self.result)
            except ValueError:
                status['result'] = self.result
        return status

    # ------------------------------------------------------------------
    # Decisions
    # ------------------------------------------------------------------
    def _check_manager(self):
        if not self.env.user.has_group('om_ai.group_ai_manager'):
            raise AccessError(self.env._('Only AI administrators approve the calls of AI apps.'))

    def _run_problem(self):
        """Why the call cannot run any more, or None."""
        user = self.user_id
        if not user.active or user.share or not user.has_group('om_ai_mcp.group_mcp_user'):
            return self.env._('The user may no longer use the MCP server.')
        if self.grant_id and not self.grant_id.active:
            return self.env._('The app was disconnected.')
        key = self.env['res.users.apikeys'].sudo().browse(self.key_id).exists() if self.key_id else None
        if self.key_id and not key:
            return self.env._('The MCP key was deleted.')
        if key and key.expiration_date and key.expiration_date < fields.Datetime.now():
            return self.env._('The MCP key expired.')
        if not self.tool_id.active:
            return self.env._('The tool was archived.')
        return None

    def action_approve(self):
        self._check_manager()
        pending = self.filtered(lambda item: item.state == 'pending')
        for company in pending.company_id:
            self.env['om.ai']._ai_check_paused(company)
        for approval in pending:
            approval._run()
        return True

    def action_refuse(self):
        self._check_manager()
        self.filtered(lambda item: item.state == 'pending').write({
            'state': 'refused', 'decided_by': self.env.uid, 'decided_on': fields.Datetime.now()})
        return True

    def _run(self):
        """Run the call as the user who made it, with the same MCP limits."""
        self.ensure_one()
        values = {'decided_by': self.env.uid, 'decided_on': fields.Datetime.now()}
        problem = self._run_problem()
        if problem:
            self.write(dict(values, state='failed', result=json.dumps({'error': problem})))
            return
        user = self.user_id
        company = self.company_id if self.company_id in user.company_ids else user.company_id
        # the companies of the call: the one it was made in first, then the others of the user
        tool = self.tool_id.with_user(user).with_context(
            om_mcp_key_id=self.key_id or False, om_mcp_grant_id=self.grant_id.id or False, om_mcp_read_only=False,
            om_mcp_approved=True, allowed_company_ids=(company | user.sudo().company_ids).ids)
        try:
            arguments = json.loads(self.arguments or '{}')
        except ValueError:
            raise UserError(self.env._('The arguments of this request cannot be read.')) from None
        status, result = tool._mcp_execute(arguments)
        self.write(dict(values, state='done' if status == 'success' else 'failed',
                        result=json.dumps(result, ensure_ascii=False, default=str)))
        self.env['om.mcp.log'].sudo().create({
            'user_id': user.id, 'company_id': company.id, 'key_id': self.key_id, 'key_name': self.key_name,
            'auth_type': 'oauth' if self.grant_id else 'key', 'grant_id': self.grant_id.id,
            'method': 'tools/call', 'tool': self.tool_code, 'model': self.model, 'target': self.name,
            'status': status if status != 'pending' else 'error',
            'error': result.get('error') if isinstance(result, dict) else False,
        })
