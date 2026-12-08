# Who is read only, and what a read-only user may still write: the records
# Odoo writes for a session to work (sign-in, presence, notifications read,
# own settings and preferences, password change). Everything else is refused.
from odoo import SUPERUSER_ID
from odoo.exceptions import UserError
from odoo.osv import expression

# model: the operations a read-only user keeps; Odoo's own rights and record
# rules still decide on which records (their own ones)
SESSION_MODELS = {
    # own preferences: kept to the user's own record and to the fields Odoo
    # lets a user write on it (SELF_WRITEABLE_FIELDS)
    'res.users': ('write',),
    # the user's own contact, which holds the name, email, image, language
    # and time zone of the preferences
    'res.partner': ('write',),
    'res.users.settings': ('create', 'write'),
    'res.users.settings.volumes': ('create', 'write', 'unlink'),
    # sign-in log, devices and presence
    'res.users.log': ('create',),
    'res.device': ('create', 'write'),
    'res.device.log': ('create', 'write'),
    'bus.presence': ('create', 'write'),
    # a message read in the inbox
    'mail.notification': ('write',),
    # the own password: the identity check and the password wizard
    'res.users.identitycheck': ('create', 'write', 'unlink'),
    'change.password.own': ('create', 'write'),
}


def refused(env):
    return UserError(env._("You are a read-only user: you cannot change data."))


def is_readonly(env, uid=None):
    """ Whether the user (the current one by default) is read only. The
    superuser and Settings users never are. """
    uid = env.uid if uid is None else uid
    if not uid or uid == SUPERUSER_ID:
        return False
    user = env['res.users'].sudo().browse(uid)
    return bool(user.om_readonly) and not user._is_system()


def session_domain(env, model_name, operation):
    """ What a read-only user may still ``operation`` on ``model_name``: a
    domain, or None when nothing. """
    if env[model_name]._transient:
        # wizards hold no data: printing a report or changing the own password
        # goes through one; what a wizard then writes is checked on its own
        return expression.TRUE_DOMAIN
    if operation not in SESSION_MODELS.get(model_name, ()):
        return None
    if model_name == 'res.users':
        return [('id', '=', env.uid)]
    if model_name == 'res.partner':
        return [('user_ids', 'in', env.uid)]
    return expression.TRUE_DOMAIN


def own_partner_fields(env):
    """ The fields of the own contact the preferences write: the targets of
    the related fields of res.users a user may write on their own user. """
    Users = env['res.users']
    names = set()
    for name in Users.SELF_WRITEABLE_FIELDS:
        field = Users._fields.get(name)
        related = getattr(field, 'related', None)
        if related and isinstance(related, str) and related.startswith('partner_id.'):
            names.add(related.split('.', 1)[1])
    return names
