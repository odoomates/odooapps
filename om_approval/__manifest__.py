{
    'name': 'Approvals - Multi-Level Approval for Any Button',
    'version': '1.1.2',
    'category': 'Productivity',
    'summary': 'Multi-level approvals for quotations, purchase orders, vendor bills, payments, transfers and any '
               'button of any app, without code: amount limits, several approvers, locked records',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'live_test_url': 'https://www.youtube.com/watch?v=jnorKxRlGOY',
    'license': 'LGPL-3',
    'depends': ['base', 'mail', 'web', 'rpc'],
    'excludes': ['approvals'],
    'data': [
        'security/om_approval_security.xml',
        'security/ir.model.access.csv',
        'data/om_approval_data.xml',
        'wizard/approval_dialog_views.xml',
        'wizard/approval_simulate_views.xml',
        'views/om_approval_flow_views.xml',
        'views/om_approval_request_views.xml',
        'views/approval_delegation_views.xml',
        'views/menu.xml',
    ],
    'demo': ['demo/om_approval_demo.xml'],
    'assets': {
        'web.assets_backend': [
            'om_approval/static/src/**/*',
        ],
        'web.assets_tests': [
            'om_approval/static/tests/tours/**/*',
        ],
    },
    'images': ['static/description/banner.gif'],
    'application': True,
}
