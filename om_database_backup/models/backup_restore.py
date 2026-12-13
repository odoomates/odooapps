"""Fetching and restoring a backup into a new database: used by the restore dialog and by
the scheduled restore test."""
import os
import subprocess
import tempfile

import odoo.modules.db
import odoo.modules.neutralize
from odoo import SUPERUSER_ID, api, sql_db
from odoo.modules.registry import Registry
from odoo.tools.misc import exec_pg_environ, find_pg_tool

from ..lib.backup_crypto import decrypt_stream, file_digests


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


def restore_dump(db_name, path, copy, neutralize):
    """Restore a database-only backup (pg_dump custom format) into the new ``db_name``."""
    odoo.modules.db._create_empty_database(db_name)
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
            odoo.modules.neutralize.neutralize_database(cr)
    registry = Registry.new(db_name)
    with registry.cursor() as cr:
        if copy:
            api.Environment(cr, SUPERUSER_ID, {})['ir.config_parameter'].init(force=True)


def restore_into(db_name, path, backup_format, copy, neutralize):
    if backup_format == 'zip':
        odoo.modules.db.restore(db_name, path, copy=copy, neutralize_database=neutralize)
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
