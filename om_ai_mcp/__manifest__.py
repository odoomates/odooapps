{
    'name': 'MCP Server - Odoo for AI Apps',
    'version': '16.0.1.0.2',
    'category': 'Productivity',
    'summary': 'MCP server for Odoo: connect Claude.ai, Claude Desktop, Claude Code, Cursor, VS Code and other MCP '
               'clients to Odoo with OAuth 2.1 sign-in or a user API key, resources and prompts, read-only access, '
               'model permissions, rate limits and an audit log',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_ai'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/om_ai_mcp_rules.xml',
        'data/om_ai_mcp_data.xml',
        'data/om_ai_mcp_tool_data.xml',
        'data/om_ai_mcp_prompt_data.xml',
        'views/om_mcp_model_access_views.xml',
        'views/om_mcp_limit_views.xml',
        'views/om_mcp_oauth_views.xml',
        'views/oauth_templates.xml',
        'views/om_ai_prompt_views.xml',
        'views/om_mcp_log_views.xml',
        'views/om_mcp_session_views.xml',
        'views/om_mcp_approval_views.xml',
        'views/om_mcp_key_views.xml',
        'views/om_mcp_connect_views.xml',
        'views/om_ai_tool_test_views.xml',
        'views/om_ai_tool_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'demo': [
        'demo/om_ai_mcp_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_ai_mcp/static/src/views/*',
        ],
    },
}
