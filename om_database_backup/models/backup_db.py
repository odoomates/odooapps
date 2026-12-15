"""Database operations of the server used by the backups (exists, list, create, restore,
drop, manifest). The database manager functions of the server refuse to work when the
database list is disabled (list_db = False); the backups have their own checks (Backup
Manager group, master password, scope), so they call the functions behind that gate."""
import logging
import os
import shutil
from contextlib import closing

from psycopg2 import sql

import odoo.modules.registry
import odoo.sql_db
from odoo.service import db as service_db
from odoo.tools import config

_logger = logging.getLogger(__name__)


def exist(db_name):
    return service_db.exp_db_exist(db_name)


def list_dbs():
    return service_db.list_dbs(force=True)


def create_empty(db_name):
    service_db._create_empty_database(db_name)


def restore(db_name, path, copy=False, neutralize_database=False):
    service_db.restore_db.__wrapped__(db_name, path, copy=copy, neutralize_database=neutralize_database)


def drop(db_name):
    """Drop a database and its filestore. Not exp_drop: it does nothing, without an error, for a
    database that is not in the db_name option when the server has no dbfilter."""
    odoo.modules.registry.Registry.delete(db_name)
    odoo.sql_db.close_db(db_name)
    with closing(odoo.sql_db.db_connect('postgres').cursor()) as cr:
        # a database cannot be dropped inside a transaction
        cr._cnx.autocommit = True
        service_db._drop_conn(cr, db_name)
        cr.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(db_name)))
    _logger.info("Backups: database %s dropped", db_name)
    filestore = config.filestore(db_name)
    if os.path.exists(filestore):
        shutil.rmtree(filestore)


def dump_manifest(cr):
    return service_db.dump_db_manifest.__wrapped__(cr)
