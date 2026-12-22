from psycopg2 import sql

from odoo import api, models

from odoo.addons.base.models.res_users import INDEX_SIZE, KEY_CRYPT_CONTEXT

MCP_SCOPES = ('mcp', 'mcp_read')


class ResUsersApikeys(models.Model):
    _inherit = 'res.users.apikeys'

    @api.model
    def _mcp_check_key(self, key):
        """Return (key id, user id, scope, name) of a valid MCP key, else None."""
        if not key or len(key) < INDEX_SIZE:
            return None
        self.env.cr.execute(sql.SQL('''
            SELECT k.id, k.user_id, k.scope, k.name, k.key
              FROM {table} k
              JOIN res_users u ON (u.id = k.user_id)
             WHERE u.active
               AND k.index = %s
               AND k.scope IN %s
        ''').format(table=sql.Identifier(self._table)), [key[:INDEX_SIZE], MCP_SCOPES])
        for key_id, user_id, scope, name, hashed in self.env.cr.fetchall():
            if KEY_CRYPT_CONTEXT.verify(key, hashed):
                return key_id, user_id, scope, name
        return None
