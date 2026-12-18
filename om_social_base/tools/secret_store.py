""" The secrets of the accounts (access tokens, app secrets...), encrypted in
the database with a key that is not in it: a copy of the database alone does
not give them. """
import base64
import hashlib
import logging
import os
import tempfile

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from odoo.exceptions import UserError
from odoo.tools import config

_logger = logging.getLogger(__name__)

KEY_CONFIG_OPTION = 'om_social_key'
KEY_ENV_VARIABLE = 'OM_SOCIAL_KEY'


class SecretKeyError(UserError):
    """ A stored secret the key of this server does not open. """


class SecretStore:
    """ AES-256-GCM. The key is the ``om_social_key`` option of the
    configuration of Odoo, else the OM_SOCIAL_KEY environment variable, else a
    file made once in the data directory. ``owner`` binds a value to its
    record and field: copied elsewhere, it does not open. """

    PREFIX = 'omss1:'

    @staticmethod
    def key_path():
        return os.path.join(config['data_dir'], 'om_social_base', 'server.key')

    @classmethod
    def _read_key(cls):
        """ The key of this server, or None when it has none yet. """
        if value := config.get(KEY_CONFIG_OPTION) or os.environ.get(KEY_ENV_VARIABLE):
            return value.strip().encode()
        try:
            with open(cls.key_path(), 'rb') as file:
                return file.read().strip() or None
        except FileNotFoundError:
            return None

    @classmethod
    def _make_key(cls):
        """ The key file, made whole under another name first: a worker never
        reads half of it, and of two workers the first one wins. """
        path = cls.key_path()
        folder = os.path.dirname(path)
        os.makedirs(folder, mode=0o700, exist_ok=True)
        if os.path.exists(path) and not os.path.getsize(path):
            os.unlink(path)
        descriptor, temporary = tempfile.mkstemp(dir=folder)
        try:
            with os.fdopen(descriptor, 'wb') as file:
                file.write(base64.b64encode(os.urandom(32)))
            if hasattr(os, 'geteuid') and os.geteuid() == 0:
                # an upgrade run as root: the key is for the user Odoo runs as, who owns the data directory
                owner = os.stat(config['data_dir'])
                os.chown(folder, owner.st_uid, owner.st_gid)
                os.chown(temporary, owner.st_uid, owner.st_gid)
            try:
                os.link(temporary, path)
            except FileExistsError:
                _logger.debug("The key of the Social Inbox was made meanwhile")
            else:
                _logger.info("The key of the secrets of the Social Inbox is made: %s", path)
        finally:
            os.unlink(temporary)
        return cls._read_key()

    @staticmethod
    def _cipher(key):
        return AESGCM(hashlib.sha256(b'om_social_base.secrets\x00' + key).digest())

    @classmethod
    def is_encrypted(cls, stored):
        return bool(stored) and stored.startswith(cls.PREFIX)

    @classmethod
    def encrypt(cls, value, owner):
        """ ``value`` as the database keeps it; False for an empty one. """
        if not value:
            return False
        nonce = os.urandom(12)
        data = cls._cipher(cls._read_key() or cls._make_key()).encrypt(nonce, value.encode(), owner.encode())
        return cls.PREFIX + base64.b64encode(nonce + data).decode()

    @classmethod
    def decrypt(cls, stored, owner):
        """ The value of ``stored``, or False for an empty one.

        :raise ValueError: the key of this server does not open it
        """
        if not stored:
            return False
        if not cls.is_encrypted(stored):
            raise ValueError("Not a stored secret")
        try:
            key = cls._read_key()
        except OSError as error:
            raise ValueError("The key of the secrets cannot be read") from error
        if not key:
            raise ValueError("No key on this server")
        try:
            raw = base64.b64decode(stored[len(cls.PREFIX):], validate=True)
            return cls._cipher(key).decrypt(raw[:12], raw[12:], owner.encode()).decode()
        except InvalidTag:
            raise ValueError("Another key made this secret") from None
