import itertools
import json
import logging

from markupsafe import escape
from werkzeug.exceptions import Forbidden, NotFound
from werkzeug.wrappers import Response

from odoo import http, _
from odoo.http import request
from odoo.http import content_disposition
from odoo.tools import html_escape

from ..models.backup_common import is_neutralized, neutralized_message, read_token

_logger = logging.getLogger(__name__)

GROUP = 'om_database_backup.group_om_backup_manager'


class OmDatabaseBackupController(http.Controller):

    @http.route('/om_database_backup/download/<int:history_id>', type='http', auth='user', methods=['GET'])
    def download(self, history_id, token=None, **kwargs):
        """Stream a backup; the link comes from the master password dialog and expires
        after five minutes."""
        payload = read_token('download', token)
        if (not payload or payload.get('h') != history_id or payload.get('u') != request.env.uid
                or payload.get('db') != request.db or not request.env.user.has_group(GROUP)):
            raise Forbidden()
        history = request.env['om.backup.history'].browse(history_id).exists()
        if not history or history.state != 'done' or not history.destination_id:
            raise NotFound()
        backend = history.destination_id._backend()
        chunks = backend.iter_download(history.remote_ref, history.file_name)
        # open the connection now, while the request's cursor still reads the destination
        first = next(chunks, b'')
        _logger.info("Backup %s downloaded by user %s", history.file_name, request.env.uid)
        headers = [
            ('Content-Type', 'application/octet-stream'),
            ('Content-Disposition', content_disposition(history.file_name)),
            ('X-Content-Type-Options', 'nosniff'),
            ('Cache-Control', 'no-store'),
        ]
        if history.size:
            headers.append(('Content-Length', str(int(history.size))))
        return Response(itertools.chain([first], chunks), headers=headers, direct_passthrough=True)

    @http.route('/om_database_backup/google/callback', type='http', auth='user', methods=['GET'])
    def google_callback(self, state=None, code=None, error=None, **kwargs):
        """Return from the Google sign-in. Only accepted with a state signed by this server
        for the signed-in user, used once."""
        payload = read_token('google', state)
        if (not payload or payload.get('u') != request.env.uid or payload.get('db') != request.db
                or not request.env.user.has_group(GROUP)):
            raise Forbidden()
        destination = request.env['om.backup.destination'].browse(payload.get('d')).exists()
        if not destination or not destination._google_check_state(payload):
            raise Forbidden()
        if error or not code:
            return self._page(_("Google Drive was not connected: %s", error or 'no code'), destination)
        try:
            destination._google_finish(code)
        except Exception as e:
            _logger.warning("Google Drive connection failed: %s", e)
            request.env.cr.rollback()
            return self._page(_("Google Drive was not connected: %s", e), destination)
        destination.config_id.message_post(body=escape(_(
            "Google Drive connected for %(name)s by %(user)s.", name=destination.name, user=request.env.user.name)))
        return request.redirect('/web#model=om.backup.config&id=%d&view_type=form' % destination.config_id.id)

    @http.route(['/om_database_backup/dropbox/callback', '/om_database_backup/onedrive/callback'], type='http',
                auth='user', methods=['GET'])
    def cloud_callback(self, state=None, code=None, error=None, error_description=None, **kwargs):
        """Return from the Dropbox or OneDrive sign-in: only accepted with a state signed by
        this server for the signed-in user, used once."""
        payload = read_token('oauth', state)
        if (not payload or payload.get('u') != request.env.uid or payload.get('db') != request.db
                or not request.env.user.has_group(GROUP)):
            raise Forbidden()
        destination = request.env['om.backup.destination'].browse(payload.get('d')).exists()
        if not destination or not request.httprequest.path.startswith(
                '/om_database_backup/%s/' % destination.kind) or not destination._cloud_check_state(payload):
            raise Forbidden()
        label = dict(destination._fields['kind']._description_selection(request.env)).get(destination.kind)
        if error or not code:
            return self._page(_("%(service)s was not connected: %(error)s", service=label,
                                            error=error_description or error or 'no code'), destination)
        try:
            destination._cloud_finish(code)
        except Exception as e:
            _logger.warning("%s connection failed: %s", label, e)
            request.env.cr.rollback()
            return self._page(_("%(service)s was not connected: %(error)s", service=label, error=e),
                              destination)
        destination.config_id.message_post(body=escape(_(
            "%(service)s connected for %(name)s by %(user)s.", service=label, name=destination.name,
            user=request.env.user.name)))
        return request.redirect('/web#model=om.backup.config&id=%d&view_type=form' % destination.config_id.id)

    def _page(self, message, destination):
        url = '/web#model=om.backup.config&id=%d&view_type=form' % destination.config_id.id
        return request.make_response(
            '<html><body style="font-family:sans-serif;padding:2em"><p>%s</p><p><a href="%s">%s</a></p></body></html>'
            % (html_escape(message), url, html_escape(_("Back to the backup configuration"))),
            headers=[('Content-Type', 'text/html; charset=utf-8')])



class OmBackupAgentController(http.Controller):
    """Endpoints of the pull agent. Authenticated by the agent's own token (header
    ``Authorization: Bearer <token>``); with several databases on the server the agent names
    its database in the ``X-Odoo-Database`` header. The agent can list and download the
    backups of its configurations and send a report; nothing else."""

    def _agent(self):
        header = request.httprequest.headers.get('Authorization') or ''
        token = header[7:].strip() if header[:7].lower() == 'bearer ' else ''
        agent = request.env['om.backup.agent'].sudo()._authenticate(token)
        if not agent:
            _logger.warning("Backups: pull agent refused from %s", request.httprequest.remote_addr)
            return None
        agent._seen(request.httprequest.remote_addr)
        return agent

    def _json(self, value, status=200):
        response = request.make_response(json.dumps(value), headers=[
            ('Content-Type', 'application/json'), ('Cache-Control', 'no-store')])
        response.status_code = status
        return response

    def _refused(self):
        if is_neutralized(request.env):
            return self._json({'error': neutralized_message(request.env)}, status=401)
        return self._json({'error': 'Unknown or revoked token.'}, status=401)

    @http.route('/om_database_backup/agent/backups', type='http', auth='public', methods=['GET'], csrf=False,
                save_session=False)
    def agent_backups(self, **kwargs):
        agent = self._agent()
        if not agent:
            return self._refused()
        return self._json({'agent': agent.name, 'backups': agent._listing()})

    @http.route('/om_database_backup/agent/backups/<int:history_id>', type='http', auth='public', methods=['GET'],
                csrf=False, save_session=False)
    def agent_download(self, history_id, **kwargs):
        agent = self._agent()
        if not agent:
            return self._refused()
        history = agent._available_lines().filtered(lambda h: h.id == history_id)
        if not history:
            return self._json({'error': 'Not a backup of this agent.'}, status=404)
        chunks = history.destination_id._backend().iter_download(history.remote_ref, history.file_name)
        first = next(chunks, b'')
        _logger.info("Backup %s fetched by pull agent %s", history.file_name, agent.name)
        headers = [('Content-Type', 'application/octet-stream'),
                   ('Content-Disposition', content_disposition(history.file_name)),
                   ('X-Content-Type-Options', 'nosniff'), ('Cache-Control', 'no-store'),
                   ('X-Backup-SHA256', history.sha256 or '')]
        if history.size:
            headers.append(('Content-Length', str(int(history.size))))
        return Response(itertools.chain([first], chunks), headers=headers, direct_passthrough=True)

    @http.route('/om_database_backup/agent/report', type='http', auth='public', methods=['POST'], csrf=False,
                save_session=False)
    def agent_report(self, **kwargs):
        agent = self._agent()
        if not agent:
            return self._refused()
        try:
            report = json.loads(request.httprequest.get_data(cache=False, as_text=True) or '{}')
        except ValueError:
            return self._json({'error': 'The report is not JSON.'}, status=400)
        if not isinstance(report, dict):
            return self._json({'error': 'The report is not a JSON object.'}, status=400)
        ok = agent._store_report(report)
        return self._json({'stored': True, 'ok': ok})
