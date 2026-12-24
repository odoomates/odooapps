from odoo.fields import Command
from odoo.tests import TransactionCase, tagged

from odoo.addons.om_ai_mcp.models.om_mcp_server import McpError

from .common import McpCommon


@tagged('post_install', '-at_install')
class TestMcpPrivacy(McpCommon, TransactionCase):
    """Privacy rules and the pause of the AI, for the connected AI apps."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()
        cls.partner.write({'city': 'Gent', 'phone': '+32470112233'})

    def rule(self, **values):
        return self.env['om.ai.privacy.rule'].create(dict({
            'model_id': self.env.ref('base.model_res_partner').id, 'protection': 'parts'}, **values))

    def read_partner(self):
        return self.call('read_record', {'model': 'res.partner', 'record_id': self.partner.id})

    def test_rules_add_up(self):
        self.partner_access.masked_field_ids = [Command.set(self.env.ref('base.field_res_partner__city').ids)]
        self.rule(hidden_field_ids=[Command.set(self.env.ref('base.field_res_partner__phone').ids)])
        error, data, _info, _result = self.read_partner()
        self.assertFalse(error, data)
        self.assertNotIn('112233', str(data))
        self.assertNotIn('Gent', str(data))
        # the permissions of the MCP server are only for AI apps
        Tool = self.env['om.ai.tool'].with_user(self.mcp_user)
        self.assertIsNone(Tool._ai_field_rule(Tool.env['res.partner'], 'city'))
        self.assertEqual(Tool._ai_field_rule(Tool.env['res.partner'], 'phone'), 'hidden')

    def test_model_kept_away(self):
        self.rule(protection='model')
        self.assertTrue(self.read_partner()[0])
        with self.assertRaises(McpError):
            self.dispatch('resources/read', {'uri': 'odoo://record/res.partner/%s' % self.partner.id})

    def test_paused(self):
        self.env.company.write({'om_ai_paused': True, 'om_ai_pause_message': 'Back on Monday'})
        self.mcp_user.company_id = self.env.company
        error, data, info, _result = self.read_partner()
        self.assertEqual((error, info['status']), (True, 'denied'))
        self.assertIn('Back on Monday', str(data))
        with self.assertRaisesRegex(McpError, 'Back on Monday'):
            self.dispatch('resources/read', {'uri': 'odoo://record/res.partner/%s' % self.partner.id})
        # connected apps stay connected
        self.assertIn('read_record', self.tool_names())
        self.env.company.om_ai_paused = False
        self.assertFalse(self.read_partner()[0])
