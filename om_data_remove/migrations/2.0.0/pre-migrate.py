from odoo.tools.sql import column_exists


def migrate(cr, version):
    """ Website requires a visibility on every view, and is loaded after this module: give the new views
    its default until post-migrate """
    if column_exists(cr, 'ir_ui_view', 'visibility'):
        cr.execute("ALTER TABLE ir_ui_view ALTER COLUMN visibility SET DEFAULT 'public'")
