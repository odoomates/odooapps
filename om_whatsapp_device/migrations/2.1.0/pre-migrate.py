from odoo.addons.om_social_base.tools import SecretStore

PARAMETER = 'om_whatsapp_device.secret'


def migrate(cr, version):
    """ The secret of the WhatsApp Bridge becomes encrypted: it stays the same,
    a running bridge keeps working. """
    cr.execute("SELECT id, value FROM ir_config_parameter WHERE key = %s", [PARAMETER])
    for parameter_id, value in cr.fetchall():
        if not value or SecretStore.is_encrypted(value):
            continue
        stored = SecretStore.encrypt(value, PARAMETER)
        if SecretStore.decrypt(stored, PARAMETER) != value:
            raise RuntimeError("The secret of the WhatsApp Bridge is not read back: the upgrade stops.")
        cr.execute("UPDATE ir_config_parameter SET value = %s WHERE id = %s", [stored, parameter_id])
