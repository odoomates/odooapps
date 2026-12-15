"""Shared helpers: server key, master password, database scope, names and signed tokens."""
import base64
import contextlib
import hashlib
import hmac
import json
import logging
import os
import re
import threading
import time
from types import SimpleNamespace
from urllib.parse import urlsplit

from odoo import _
from odoo.exceptions import AccessDenied, UserError
from odoo.http import db_filter, request
from odoo.tools import config

from ..lib.backup_crypto import SecretBox
from . import backup_db

_logger = logging.getLogger(__name__)

KEY_CONFIG_OPTION = 'om_backup_key'
KEY_ENV_VARIABLE = 'OM_BACKUP_KEY'
REQUIRE_MASTER_CONFIG_OPTION = 'om_backup_require_master_password'
REQUIRE_MASTER_PARAM = 'om_database_backup.require_master_password'
IDENTITY_CHECK_SECONDS = 10 * 60
PASSPHRASE_CONFIG_OPTION = 'om_backup_passphrase'
PASSPHRASE_ENV_VARIABLE = 'OM_BACKUP_PASSPHRASE'
# Our backup files, and only these, may ever be deleted by the retention.
FILE_NAME_RE = re.compile(r'^ombk_[A-Za-z0-9_.-]+_\d{8}T\d{6}Z_[0-9a-f]{8}\.(zip|dump)(\.enc)?$')
DB_NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]*$')

_local = threading.local()


def _key_file_path():
    return os.path.join(config['data_dir'], 'om_database_backup', 'server.key')


def server_key():
    """Key protecting the stored secrets, kept outside the database: the ``om_backup_key``
    option of the server configuration file, the OM_BACKUP_KEY environment variable, or a
    key file created once in the data directory (readable by the server user only)."""
    value = config.get(KEY_CONFIG_OPTION) or os.environ.get(KEY_ENV_VARIABLE)
    if value:
        return value.encode('utf-8')
    path = _key_file_path()
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            _logger.info("The backup secrets key file was created meanwhile")
        else:
            with os.fdopen(fd, 'w') as f:
                f.write(base64.b64encode(os.urandom(32)).decode('ascii'))
            _logger.info("Created the backup secrets key file %s", path)
    with open(path, encoding='utf-8') as f:
        return f.read().strip().encode('utf-8')


def secret_box():
    return SecretBox(server_key())


def configured_passphrase():
    return config.get(PASSPHRASE_CONFIG_OPTION) or os.environ.get(PASSPHRASE_ENV_VARIABLE) or ''


def _token_key(purpose):
    return hmac.new(server_key(), b'om_database_backup.token.' + purpose.encode(), hashlib.sha256).digest()


def sign_token(purpose, payload):
    body = base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode()).decode().rstrip('=')
    signature = hmac.new(_token_key(purpose), body.encode(), hashlib.sha256).digest()
    return body + '.' + base64.urlsafe_b64encode(signature).decode().rstrip('=')


def read_token(purpose, token):
    """Payload of a token signed by ``sign_token``, or None when the signature is wrong
    or the token expired (``exp`` key)."""
    try:
        body, signature = (token or '').split('.', 1)
        expected = hmac.new(_token_key(purpose), body.encode(), hashlib.sha256).digest()
        given = base64.urlsafe_b64decode(signature + '=' * (-len(signature) % 4))
        if not hmac.compare_digest(expected, given):
            return None
        payload = json.loads(base64.urlsafe_b64decode(body + '=' * (-len(body) % 4)))
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict) or payload.get('exp', 0) < time.time():
        return None
    return payload


def is_odoo_sh():
    """Running on Odoo.sh: the platform sets ODOO_STAGE (production, staging or dev)."""
    return bool(os.environ.get('ODOO_STAGE'))


def is_neutralized(env):
    """True on a neutralized copy (test, staging): backups are switched off there."""
    value = env['ir.config_parameter'].sudo().get_param('database.is_neutralized') or ''
    return value.strip().lower() in ('true', '1', 'yes')


def neutralized_message(env):
    return _("This database is neutralized: backups are switched off. It is a test or staging copy; "
                 "backups run only on the production database.")


def check_not_neutralized(env):
    """Refuse a backup action on a neutralized copy, with one clear message."""
    if is_neutralized(env):
        raise UserError(neutralized_message(env))


def master_password_forced():
    """``om_backup_require_master_password = True`` in the server configuration: a hosting
    provider enforces the master password, the setting cannot turn it off."""
    return str(config.get(REQUIRE_MASTER_CONFIG_OPTION) or '').strip().lower() in ('1', 'true', 'yes', 'on')


def master_password_required(env):
    """Whether the protected actions ask for the master password (setting of the database),
    or for the user's own password. Default: on, except on Odoo.sh where the master
    password is held by the platform."""
    if master_password_forced():
        return True
    value = env['ir.config_parameter'].sudo().get_param(REQUIRE_MASTER_PARAM)
    if value in ('True', 'False'):
        return value == 'True'
    return not is_odoo_sh()


def check_identity(env, password):
    """Odoo's identity check: the user's own password, or an identity check passed in this
    session in the last ten minutes. A stolen open session alone is not enough."""
    recent = request and request.session.get('identity-check-last', 0) > time.time() - IDENTITY_CHECK_SECONDS
    if not password and recent:
        return
    if not password:
        raise AccessDenied(_("This change needs your password."))
    try:
        env.user._check_credentials(password, {'interactive': True})
    except AccessDenied:
        _logger.warning("Backups: wrong password given by user %s on %s", env.uid, env.cr.dbname)
        raise AccessDenied(_("Wrong password.")) from None
    if request:
        request.session['identity-check-last'] = time.time()


def check_protected(env, password):
    """Check for a protected action: the master password, or the user's own password when the
    setting allows it."""
    if master_password_required(env):
        check_master_password(env, password)
    else:
        check_identity(env, password)


def check_master_password(env, password):
    """The master password of the server configuration, checked every time, never stored."""
    if not password:
        raise AccessDenied(_("This change needs the master password (the database manager password)."))
    if not config.verify_admin_password(password):
        _logger.warning("Backups: wrong master password given by user %s on %s", env.uid, env.cr.dbname)
        raise AccessDenied(_("Wrong master password."))


@contextlib.contextmanager
def master_password_checked():
    """Marks, for the current thread only, that the protected values may be written
    (master password just checked, or an internal write of the module)."""
    previous = getattr(_local, 'checked', False)
    _local.checked = True
    try:
        yield
    finally:
        _local.checked = previous


def is_master_password_checked():
    return getattr(_local, 'checked', False)


def allowed_databases(env):
    """Databases a configuration may back up beyond the current one: the databases of
    this server that the dbfilter shows; none when the database list is disabled."""
    if not config['list_db'] or is_odoo_sh():
        return [env.cr.dbname]
    dbs = backup_db.list_dbs()
    base_url = env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
    host = urlsplit(base_url).netloc
    # the dbfilter of the server reads the host of a request: give it the host of the base URL
    allowed = db_filter(dbs, httprequest=SimpleNamespace(environ={'HTTP_HOST': host}))
    if env.cr.dbname not in allowed:
        allowed.append(env.cr.dbname)
    return sorted(set(allowed))


def human_size(size):
    size = float(size or 0)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if size < 1024 or unit == 'TB':
            return ('%d %s' if unit == 'B' else '%.1f %s') % (size, unit)
        size /= 1024
    return ''


def webhook_signature(secret, timestamp, body):
    """Signature of a webhook body: ``sha256=`` + HMAC-SHA256(secret, timestamp + '.' + body)."""
    message = ('%s.%s' % (timestamp, body)).encode('utf-8')
    return 'sha256=' + hmac.new(secret.encode('utf-8'), message, hashlib.sha256).hexdigest()


def hash_agent_token(token):
    return hashlib.sha256(('om_database_backup.agent.' + (token or '')).encode('utf-8')).hexdigest()
