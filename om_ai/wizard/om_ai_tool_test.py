import json
import time

import psycopg2

from odoo import api, fields, models
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError

EXAMPLES = {'string': '', 'integer': 0, 'number': 0, 'boolean': False, 'array': [], 'object': {}}


class OmAiToolTest(models.TransientModel):
    """Try a tool from its form, as the AI would call it."""
    _name = 'om.ai.tool.test'
    _description = 'Test an AI Tool'

    tool_id = fields.Many2one('om.ai.tool', required=True, readonly=True, ondelete='cascade')
    read_only = fields.Boolean(related='tool_id.read_only')
    channel = fields.Selection([('odoo', 'AI in Odoo')], string='Called By', default='odoo', required=True)
    arguments = fields.Text(required=True, default='{}')
    undo = fields.Boolean(string='Undo the Changes', default=True,
                          help='What the tool saves in Odoo is taken back after the test.')
    trial_problem = fields.Char(compute='_compute_trial_problem')
    confirm_real = fields.Boolean(string='Run it for real')
    status = fields.Selection([
        ('success', 'Success'),
        ('pending', 'Would Wait for Approval'),
        ('denied', 'Denied'),
        ('tool_error', 'Error'),
    ], readonly=True)
    duration = fields.Float(string='Duration (ms)', digits=(16, 1), readonly=True)
    result = fields.Text(readonly=True)

    @api.depends('tool_id')
    def _compute_trial_problem(self):
        for test in self:
            test.trial_problem = test.tool_id._ai_trial_problem() if test.tool_id else False

    @api.model
    def default_get(self, fields):
        values = super().default_get(fields)
        tool = self.env['om.ai.tool'].browse(values.get('tool_id') or self.env.context.get('default_tool_id'))
        if tool and 'arguments' in fields:
            values['arguments'] = json.dumps(self._example(tool._get_parameters()), indent=2, ensure_ascii=False)
        return values

    @api.model
    def _example(self, schema):
        """The required arguments, empty, ready to fill in."""
        properties = schema.get('properties') or {}
        result = {}
        for name in schema.get('required') or []:
            info = properties.get(name) or {}
            result[name] = info.get('default', EXAMPLES.get(str(info.get('type')), ''))
        return result

    def action_run(self):
        self.ensure_one()
        if not self.env.user.has_group('om_ai.group_ai_manager'):
            raise AccessError(self.env._('Only AI administrators test the tools.'))
        try:
            arguments = json.loads(self.arguments or '{}')
        except ValueError as error:
            raise UserError(self.env._('The arguments are not valid JSON: %s', error)) from None
        if not isinstance(arguments, dict):
            raise UserError(self.env._('The arguments must be a JSON object: {"name": value}.'))
        started = time.monotonic()
        status, result = self._run(arguments)
        self.write({
            'status': status,
            'duration': (time.monotonic() - started) * 1000,
            'result': json.dumps(self._short(result), indent=2, ensure_ascii=False, default=str),
            'confirm_real': False,
        })
        return {'type': 'ir.actions.act_window', 'name': self.env._('Test an AI Tool'), 'res_model': self._name,
                'res_id': self.id, 'views': [(False, 'form')], 'target': 'new'}

    def _get_tool(self):
        """(tool, refusal): the tool as the AI gets it, never as superuser."""
        tool = self.tool_id.with_env(self.env(su=False)).with_context(om_ai_test=True)
        if tool not in tool._get_available():
            return tool, self.env._('The AI does not get this tool for you: you are not in its groups, or it only '
                                    'works inside a conversation.')
        return tool, None

    def _run(self, arguments):
        """(status, result) of the test."""
        tool, refusal = self._get_tool()
        if refusal:
            return 'denied', {'error': refusal}
        problem = tool._ai_argument_problem(arguments)
        if problem:
            return 'tool_error', {'error': problem}
        read_only = tool.sudo().read_only
        if self.trial_problem and not read_only and not self.confirm_real:
            return 'denied', {'error': self.env._('Nothing was called. Tick "Run it for real" first.')}
        if self.undo and not read_only and not self.trial_problem:
            return self._run_trial(tool, arguments)
        return self._run_real(tool, arguments)

    def _run_trial(self, tool, arguments):
        try:
            return 'success', tool._ai_trial(arguments)
        except AccessError as error:
            return 'denied', {'error': str(error)}
        except (MissingError, UserError, ValidationError, ValueError, TypeError, KeyError) as error:
            return 'tool_error', {'error': str(error.args[0] if error.args else error)}
        except psycopg2.IntegrityError as error:
            return 'tool_error', {'error': tool._ai_integrity_message(error)}

    def _run_real(self, tool, arguments):
        result = tool._execute(arguments)
        failed = isinstance(result, dict) and set(result) == {'error'}
        return 'tool_error' if failed else 'success', result

    @api.model
    def _short(self, result):
        """The result without the content of files."""
        if not isinstance(result, dict):
            return result
        return {key: dict(value, data='(%s characters)' % len(value.get('data') or ''))
                if key in ('image', 'blob') and isinstance(value, dict) else value for key, value in result.items()}
