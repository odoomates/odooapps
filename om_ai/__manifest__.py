{
    'name': 'AI Engine - Your Own AI Providers',
    'version': '16.0.1.0.1',
    'category': 'Productivity',
    'summary': 'AI engine for Odoo with your own provider or a local model: OpenAI compatible APIs, '
               'Claude, Gemini, Azure OpenAI, Mistral, Groq, DeepSeek, OpenRouter, Ollama, LM Studio, '
               'tool calling, usage log, daily limits, prompt templates, AI chat in Discuss',
    'sequence': 10,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['mail', 'web_editor'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/om_ai_rules.xml',
        'data/om_ai_data.xml',
        'data/om_ai_tool_data.xml',
        'data/om_ai_prompt_data.xml',
        'views/om_ai_provider_views.xml',
        'views/om_ai_model_views.xml',
        'views/om_ai_prompt_views.xml',
        'views/om_ai_tool_test_views.xml',
        'views/om_ai_tool_views.xml',
        'views/om_ai_change_views.xml',
        'views/om_ai_usage_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'demo': [
        'demo/om_ai_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_ai/static/src/discuss/*.js',
        ],
        'web_editor.assets_wysiwyg': [
            'om_ai/static/src/editor/**/*',
        ],
    },
    'post_init_hook': '_post_init_hook',
    'application': True,
}
