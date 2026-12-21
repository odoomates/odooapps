#!/usr/bin/env python3
"""Odoo MCP bridge: connects an MCP client that only starts local servers
(stdio transport) to the MCP server of an Odoo database (Streamable HTTP).

It needs Python 3.8 or later and nothing else. Usage:

    ODOO_MCP_KEY=<your MCP key> python3 odoo_mcp_bridge.py https://odoo.example.com/mcp

Settings (environment):
    ODOO_MCP_KEY       the MCP key of the user (required)
    ODOO_MCP_URL       the endpoint, when it is not given as the argument
    ODOO_MCP_DATABASE  the database, when the server hosts several
    ODOO_MCP_TIMEOUT   seconds to wait for an answer (default 300)

The client writes JSON-RPC messages to the standard input, one per line; the
answers of Odoo come back on the standard output, one per line. Messages about
the bridge itself go to the standard error.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from urllib.parse import urlsplit

SESSION_HEADER = 'Mcp-Session-Id'
VERSION_HEADER = 'MCP-Protocol-Version'
BRIDGE_ERROR = -32000
PARSE_ERROR = -32700
LOOPBACK = ('localhost', '127.0.0.1', '::1')


def log(text):
    sys.stderr.write('odoo-mcp-bridge: %s\n' % text)
    sys.stderr.flush()


def check_url(url):
    """Return an error text when the endpoint cannot be used, else None.
    Keys travel in clear on http: only https, or http on this computer."""
    parts = urlsplit(url or '')
    if parts.scheme not in ('http', 'https') or not parts.netloc:
        return 'the endpoint must be an http(s) URL, such as https://odoo.example.com/mcp'
    if parts.scheme == 'http' and (parts.hostname or '') not in LOOPBACK:
        return 'use https: the key must not travel in clear over the network'
    return None


def sse_messages(text):
    """The JSON messages of a text/event-stream answer."""
    messages = []
    data = []
    for line in text.splitlines() + ['']:
        if line.startswith('data:'):
            data.append(line[5:].lstrip(' '))
        elif not line.strip() and data:
            messages.append(json.loads('\n'.join(data)))
            data = []
    return messages


class Bridge:
    """Forward stdio messages to the HTTP endpoint and the answers back."""

    def __init__(self, url, key, database=None, timeout=300, opener=None):
        self.url = url
        self.key = key
        self.database = database
        self.timeout = timeout
        self.opener = opener or urllib.request.build_opener()
        self.session = None
        self.version = None
        self.initialize = None

    def headers(self):
        headers = {
            'Authorization': 'Bearer %s' % self.key,
            'Content-Type': 'application/json',
            'Accept': 'application/json, text/event-stream',
            'User-Agent': 'odoo-mcp-bridge',
        }
        if self.database:
            headers['X-Odoo-Database'] = self.database
        if self.session:
            headers[SESSION_HEADER] = self.session
        if self.version:
            headers[VERSION_HEADER] = self.version
        return headers

    def send(self, body, method='POST'):
        """(status, headers, text) of one HTTP request."""
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.url, data=data, headers=self.headers(), method=method)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                return response.status, response.headers, response.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.headers, error.read().decode('utf-8', 'replace')

    def answers(self, status, headers, text):
        """The JSON-RPC messages of an HTTP answer."""
        if not text.strip():
            return []
        try:
            if 'text/event-stream' in (headers.get('Content-Type') or ''):
                return sse_messages(text)
            payload = json.loads(text)
        except ValueError:
            if status >= 400:
                # an error page of a proxy or of the web server
                return []
            raise
        return payload if isinstance(payload, list) else [payload]

    def forward(self, message):
        """The messages to write back for one message of the client."""
        if isinstance(message, dict) and message.get('method') == 'initialize':
            self.session = self.version = None
            self.initialize = message
        try:
            status, headers, text = self.send(message)
            if status == 404 and self.session and self.initialize is not message:
                # the session ended on the server (expired or ended in Odoo): start a new one
                log('session ended by the server, starting a new one')
                self.session = None
                self.restart()
                status, headers, text = self.send(message)
            answers = self.answers(status, headers, text)
        except (OSError, ValueError) as error:
            return self.error_for(message, 'Odoo did not answer: %s' % error)
        if headers.get(SESSION_HEADER):
            self.session = headers[SESSION_HEADER]
        for answer in answers:
            result = answer.get('result') if isinstance(answer, dict) else None
            if isinstance(result, dict) and isinstance(result.get('protocolVersion'), str):
                self.version = result['protocolVersion']
        if status >= 400:
            return self.http_error(message, status, answers)
        return answers

    def restart(self):
        """Open a new session with the first initialize of the client."""
        if not self.initialize:
            return
        status, headers, _text = self.send(self.initialize)
        if status < 400 and headers.get(SESSION_HEADER):
            self.session = headers[SESSION_HEADER]
            self.send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})

    def http_error(self, message, status, answers):
        """A JSON-RPC error with the id of the request for an HTTP error, so
        the client never waits for an answer that does not come."""
        with_id = [answer for answer in answers if isinstance(answer, dict) and answer.get('id') is not None]
        if with_id:
            return with_id
        text = 'HTTP %s' % status
        for answer in answers:
            if isinstance(answer, dict) and isinstance(answer.get('error'), dict):
                text = '%s: %s' % (text, answer['error'].get('message'))
        return self.error_for(message, text)

    @staticmethod
    def error_for(message, text):
        requests = message if isinstance(message, list) else [message]
        return [{'jsonrpc': '2.0', 'id': item['id'], 'error': {'code': BRIDGE_ERROR, 'message': text}}
                for item in requests if isinstance(item, dict) and item.get('id') is not None]

    def close(self):
        """End the session on the server."""
        if self.session:
            try:
                self.send(None, method='DELETE')
            except OSError:
                pass
            self.session = None

    def run(self, stdin, stdout):
        try:
            for line in stdin:
                if not line.strip():
                    continue
                try:
                    message = json.loads(line)
                except ValueError:
                    replies = [{'jsonrpc': '2.0', 'id': None, 'error': {'code': PARSE_ERROR, 'message': 'Parse error'}}]
                else:
                    replies = self.forward(message)
                for reply in replies:
                    stdout.write(json.dumps(reply, ensure_ascii=False) + '\n')
                stdout.flush()
        finally:
            self.close()


def main(argv=None, environ=None):
    argv = sys.argv[1:] if argv is None else argv
    environ = os.environ if environ is None else environ
    url = argv[0] if argv else environ.get('ODOO_MCP_URL', '')
    key = environ.get('ODOO_MCP_KEY', '').strip()
    problem = check_url(url) or (not key and 'set ODOO_MCP_KEY to your MCP key')
    if problem:
        log(problem)
        return 2
    try:
        timeout = float(environ.get('ODOO_MCP_TIMEOUT') or 300)
    except ValueError:
        timeout = 300
    bridge = Bridge(url, key, database=environ.get('ODOO_MCP_DATABASE') or None, timeout=timeout)
    try:
        bridge.run(sys.stdin, sys.stdout)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
