"""Database operations of the server used by the backups (exists, list, create, restore,
drop, manifest). The database manager functions of the server refuse to work when the
database list is disabled (list_db = False); the backups have their own checks (Backup
Manager group, master password, scope), so they call the functions behind that gate."""
from odoo.service import db as service_db


def exist(db_name):
    return service_db.exp_db_exist(db_name)


def list_dbs():
    return service_db.list_dbs(force=True)


def create_empty(db_name):
    service_db._create_empty_database(db_name)


def restore(db_name, path, copy=False, neutralize_database=False):
    service_db.restore_db.__wrapped__(db_name, path, copy=copy, neutralize_database=neutralize_database)


def drop(db_name):
    service_db.exp_drop.__wrapped__(db_name)


def dump_manifest(cr):
    return service_db.dump_db_manifest.__wrapped__(cr)
