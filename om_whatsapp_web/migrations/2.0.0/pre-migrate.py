from odoo.tools import SQL, sql

PREFIXES = ('om_whatsapp_web_',)


def migrate(cr, version):
    """ The WhatsApp Web fields of the WhatsApp accounts go to the social accounts,
    which have the same ids: the columns are made before the fields are
    loaded, so that Odoo keeps their values instead of filling in defaults. """
    if not (sql.table_exists(cr, 'om_whatsapp_account') and sql.table_exists(cr, 'om_social_account')):
        return
    cr.execute("""
        SELECT attname, format_type(atttypid, atttypmod) FROM pg_attribute
         WHERE attrelid = 'om_whatsapp_account'::regclass AND attnum > 0 AND NOT attisdropped
    """)
    columns = [(name, kind) for name, kind in cr.fetchall() if name.startswith(PREFIXES)]
    for name, kind in columns:
        if not sql.column_exists(cr, 'om_social_account', name):
            # the type as PostgreSQL gives it (format_type)
            cr.execute(SQL('ALTER TABLE om_social_account ADD COLUMN %s %s', SQL.identifier(name), SQL(kind)))
    if columns:
        assignments = SQL(', ').join(
            SQL('%s = old.%s', SQL.identifier(name), SQL.identifier(name)) for name, _kind in columns)
        cr.execute(SQL("UPDATE om_social_account new SET %s FROM om_whatsapp_account old WHERE old.id = new.id",
                       assignments))
    differences = SQL(' OR ').join(
        SQL('new.%s IS DISTINCT FROM old.%s', SQL.identifier(name), SQL.identifier(name)) for name, _kind in columns)
    cr.execute(SQL("""
        SELECT COUNT(*) FROM om_whatsapp_account old JOIN om_social_account new ON new.id = old.id
         WHERE %s
    """, differences or SQL('FALSE')))
    if differ := cr.fetchone()[0]:
        raise RuntimeError(f"{differ} account(s) did not keep their {', '.join(PREFIXES)} fields: the upgrade stops.")
