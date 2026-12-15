"""Fetching and restoring a backup into a new database: used by the restore dialog and by
the scheduled restore test."""
import logging
import os
import shutil
import subprocess
import tempfile
import zipfile

import odoo
from odoo import SUPERUSER_ID, api, sql_db
from odoo.modules.module import get_module_resource
from odoo.modules.registry import Registry
from odoo.tools.misc import exec_pg_environ, file_open, find_pg_tool

from ..lib.backup_crypto import decrypt_stream, file_digests
from . import backup_db


_logger = logging.getLogger(__name__)

# What a neutralized copy must not do: send emails, fetch emails, run scheduled actions.
NEUTRALIZE_QUERIES = [
    "UPDATE ir_mail_server SET active = false",
    # a dummy server, so the outgoing server of the server configuration is not used either
    "INSERT INTO ir_mail_server (name, smtp_port, smtp_host, smtp_encryption, active, smtp_authentication, sequence) "
    "VALUES ('neutralization - disable emails', 1025, 'invalid', 'none', true, 'login', 10)",
    "UPDATE ir_cron SET active = false WHERE id NOT IN (SELECT res_id FROM ir_model_data "
    "WHERE model = 'ir.cron' AND module = 'base' AND name = 'autovacuum_job')",
    "INSERT INTO ir_config_parameter (key, value) VALUES ('database.is_neutralized', true) "
    "ON CONFLICT (key) DO UPDATE SET value = true",
]
TABLE_QUERIES = {
    'mail_template': "UPDATE mail_template SET mail_server_id = NULL",
    'fetchmail_server': "UPDATE fetchmail_server SET active = false",
}


class RestoreError(Exception):
    pass


class ChecksumMismatch(RestoreError):
    pass


def fetch_backup(history, tmpdir, passphrase):
    """Download the backup of ``history``, check it against the size and SHA-256 recorded
    when it was made, decrypt it; returns the path of the plain file."""
    path = os.path.join(tmpdir, history.file_name)
    backend = history.destination_id._backend()
    with open(path, 'wb') as f:
        backend.download_to(history.remote_ref, history.file_name, f)
    size, sha256, _md5 = file_digests(path)
    if size != int(history.size) or (history.sha256 and sha256 != history.sha256):
        raise ChecksumMismatch("The stored file differs from the backup that was made (size or SHA-256).")
    if not passphrase:
        return path
    plain = path + '.plain'
    with open(path, 'rb') as src, open(plain, 'wb') as dst:
        decrypt_stream(src, dst, passphrase)
    os.remove(path)
    return plain


def neutralize_database(cr):
    """Neutralize a restored copy before a server opens it: no emails sent or fetched, no
    scheduled actions (but the database cleanup), ``database.is_neutralized`` set, then the
    ``data/neutralize.sql`` of every installed module that has one (this module's switches
    the backups off and drops the storage keys)."""
    for query in NEUTRALIZE_QUERIES:
        cr.execute(query)
    for table, query in TABLE_QUERIES.items():
        cr.execute("SELECT 1 FROM information_schema.tables WHERE table_name = %s AND table_schema = current_schema()",
                   (table,))
        if cr.fetchone():
            cr.execute(query)
    cr.execute("SELECT name FROM ir_module_module WHERE state IN ('installed', 'to upgrade', 'to remove')")
    for (module,) in cr.fetchall():
        path = get_module_resource(module, 'data', 'neutralize.sql')
        if path:
            with file_open(path) as f:
                query = f.read().strip()
            if query:
                cr.execute(query)
    _logger.info("Restored database %s neutralized", cr.dbname)


def restore_zip(db_name, path, copy):
    """Restore a full backup (zip of the database manager) into the new ``db_name`` and
    neutralize it before a registry opens it: the same steps as the database manager."""
    backup_db.create_empty(db_name)
    with tempfile.TemporaryDirectory() as dump_dir:
        with zipfile.ZipFile(path, 'r') as z:
            # only the known members
            filestore = [m for m in z.namelist() if m.startswith('filestore/')]
            z.extractall(dump_dir, ['dump.sql'] + filestore)
        with tempfile.TemporaryFile() as errors:
            result = subprocess.run(
                [find_pg_tool('psql'), '-q', '-f', os.path.join(dump_dir, 'dump.sql'), '--dbname=' + db_name],
                env=exec_pg_environ(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors,
                check=False)
            errors.seek(0)
            text = errors.read()[-3000:].decode('utf-8', 'replace').strip()
        if result.returncode != 0:
            raise RestoreError("psql failed (exit code %s): %s" % (result.returncode, text))
        with sql_db.db_connect(db_name).cursor() as cr:
            neutralize_database(cr)
        registry = Registry.new(db_name)
        with registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            if copy:
                env['ir.config_parameter'].init(force=True)
            if filestore:
                shutil.move(os.path.join(dump_dir, 'filestore'), env['ir.attachment']._filestore())


def restore_dump(db_name, path, copy, neutralize):
    """Restore a database-only backup (pg_dump custom format) into the new ``db_name``."""
    backup_db.create_empty(db_name)
    with tempfile.TemporaryFile() as errors:
        result = subprocess.run(
            [find_pg_tool('pg_restore'), '--no-owner', '--no-acl', '--dbname', db_name, path],
            env=exec_pg_environ(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors,
            check=False)
        errors.seek(0)
        text = errors.read()[-3000:].decode('utf-8', 'replace').strip()
    if result.returncode != 0:
        raise RestoreError("pg_restore failed (exit code %s): %s" % (result.returncode, text))
    if neutralize:
        with sql_db.db_connect(db_name).cursor() as cr:
            neutralize_database(cr)
    registry = Registry.new(db_name)
    with registry.cursor() as cr:
        # keep the environment until the cursor commits: the commit writes only what a live
        # environment still holds
        env = api.Environment(cr, SUPERUSER_ID, {})
        if copy:
            env['ir.config_parameter'].init(force=True)


def restore_into(db_name, path, backup_format, copy, neutralize):
    if backup_format == 'zip' and neutralize:
        restore_zip(db_name, path, copy)
    elif backup_format == 'zip':
        backup_db.restore(db_name, path, copy=copy)
    else:
        restore_dump(db_name, path, copy, neutralize)


def check_restored(db_name, backup_format):
    """Open the restored database like a server does and read a few things; returns a short
    report. Raises when the database does not open."""
    registry = Registry(db_name)
    with registry.cursor() as cr:
        env = api.Environment(cr, SUPERUSER_ID, {})
        modules = env['ir.module.module'].search_count([('state', '=', 'installed')])
        if not modules or not env['ir.module.module'].search_count(
                [('name', '=', 'base'), ('state', '=', 'installed')]):
            raise RestoreError("The restored database has no installed base module.")
        users = env['res.users'].with_context(active_test=False).search_count([])
        partners = env['res.partner'].with_context(active_test=False).search_count([])
        companies = env['res.company'].search_count([])
        cr.execute("SELECT count(*) FROM ir_attachment")
        attachments = cr.fetchone()[0]
        text = "Opened: %s modules, %s companies, %s users, %s partners, %s attachments" % (
            modules, companies, users, partners, attachments)
        if backup_format == 'zip':
            cr.execute("SELECT store_fname FROM ir_attachment WHERE store_fname IS NOT NULL "
                       "ORDER BY id DESC LIMIT 50")
            names = [row[0] for row in cr.fetchall()]
            filestore = odoo.tools.config.filestore(db_name)
            missing = [n for n in names if not os.path.isfile(os.path.join(filestore, n))]
            if missing:
                raise RestoreError("%s of the %s newest attachment files are missing from the restored filestore."
                                   % (len(missing), len(names)))
            text += ", %s newest files present" % len(names)
    return text + "."
