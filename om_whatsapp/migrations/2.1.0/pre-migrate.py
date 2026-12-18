import logging

from odoo.tools import SQL, sql

from odoo.addons.om_social_base.tools import SecretStore

_logger = logging.getLogger(__name__)

ACCOUNT = 'om.social.account'


def migrate(cr, version):
    """ The access tokens, app secrets, PINs and verify tokens stored as they
    are become encrypted, each read back before the clear one goes. """
    for name in ('meta_access_token', 'meta_app_secret', 'meta_pin', 'meta_verify_token'):
        if not sql.column_exists(cr, 'om_social_account', name):
            continue
        encrypted = f'{name}_encrypted'
        if not sql.column_exists(cr, 'om_social_account', encrypted):
            sql.create_column(cr, 'om_social_account', encrypted, 'varchar')
        cr.execute(SQL("SELECT id, %s FROM om_social_account WHERE %s IS NOT NULL AND %s != '' AND %s IS NULL",
                       SQL.identifier(name), SQL.identifier(name), SQL.identifier(name), SQL.identifier(encrypted)))
        rows = cr.fetchall()
        for account_id, value in rows:
            owner = f'{ACCOUNT}:{account_id}:{name}'
            stored = SecretStore.encrypt(value, owner)
            if SecretStore.decrypt(stored, owner) != value:
                raise RuntimeError(f"The {name} of the account {account_id} is not read back: the upgrade stops.")
            cr.execute(SQL("UPDATE om_social_account SET %s = %s, %s = NULL WHERE id = %s",
                           SQL.identifier(encrypted), stored, SQL.identifier(name), account_id))
        cr.execute(SQL("ALTER TABLE om_social_account DROP COLUMN %s", SQL.identifier(name)))
        _logger.info("%s of %s WhatsApp account(s) encrypted", name, len(rows))
    # the assistant: what was typed in it is not kept
    for name in ('access_token', 'app_secret'):
        if sql.column_exists(cr, 'om_whatsapp_meta_setup', name):
            cr.execute(SQL("UPDATE om_whatsapp_meta_setup SET %s = NULL", SQL.identifier(name)))
            cr.execute(SQL("ALTER TABLE om_whatsapp_meta_setup DROP COLUMN %s", SQL.identifier(name)))
