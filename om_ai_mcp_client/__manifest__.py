{
    'name': 'MCP Client - Outside Tools for AI Agents',
    'version': '17.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Let the AI agents of Odoo use the tools of outside MCP servers: Streamable HTTP, bearer '
               'tokens or OAuth sign-in with PKCE, per tool on/off and read-only choice, allowed groups, usage log',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_ai'],
    'data': [
        'security/ir.model.access.csv',
        'views/om_ai_mcp_remote_views.xml',
        'views/om_ai_tool_views.xml',
        'views/om_ai_usage_views.xml',
        'views/menus.xml',
    ],
}
