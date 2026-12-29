from odoo.tools.sql import column_exists


def migrate(cr, version):
    if column_exists(cr, 'ir_ui_view', 'visibility'):
        cr.execute("ALTER TABLE ir_ui_view ALTER COLUMN visibility DROP DEFAULT")
    # The screens are custom models now: drop the tables of the wizards they replace
    cr.execute("""
        DROP TABLE IF EXISTS om_data_remove_table_om_data_remove_table_wizard_rel, om_data_remove_table_wizard,
                             om_data_remove_table, om_data_remove_report, om_data_remove_wizard, om_data_remove
    """)
