"""Minimal Azure Blob Storage client over ``requests``: Shared Key or SAS token.

A file is sent as blocks; every block carries its Content-MD5, so the service refuses
a block that arrives damaged. The block list is then committed in one call.
"""
import base64
import hashlib
import hmac
import logging
import xml.etree.ElementTree as ET
from email.utils import formatdate
from urllib.parse import parse_qsl, quote, urlsplit

import requests

_logger = logging.getLogger(__name__)

TIMEOUT = (30, 300)
API_VERSION = '2021-08-06'
MIN_BLOCK_SIZE = 8 * 1024 * 1024
MAX_BLOCKS = 50000


class AzureError(Exception):
    pass


def block_size_for(size):
    block = MIN_BLOCK_SIZE
    while size / block > MAX_BLOCKS - 1:
        block *= 2
    return block


def _error_text(response):
    try:
        root = ET.fromstring(response.content)
        return ('%s %s' % (root.findtext('Code') or '', (root.findtext('Message') or '').split('\n')[0])).strip()
    except ET.ParseError:
        return response.reason or str(response.status_code)


class AzureBlobClient:

    def __init__(self, account, container, account_key=None, sas_token=None, endpoint=None, session=None):
        if not account or not container:
            raise AzureError("The storage account and the container are required.")
        if not (account_key or sas_token):
            raise AzureError("An account key or a SAS token is required.")
        endpoint = (endpoint or 'https://%s.blob.core.windows.net' % account).strip().rstrip('/')
        if not endpoint.startswith(('https://', 'http://')):
            endpoint = 'https://' + endpoint
        self.endpoint = endpoint
        self.account = account
        self.container = container
        self.account_key = base64.b64decode(account_key) if account_key else None
        self.sas = [(k, v) for k, v in parse_qsl((sas_token or '').lstrip('?'), keep_blank_values=True)]
        self.session = session or requests.Session()

    def _path(self, blob):
        base = urlsplit(self.endpoint).path.rstrip('/')
        path = '%s/%s' % (base, quote(self.container, safe=''))
        if blob:
            path += '/' + quote(blob, safe='/-_.~')
        return path

    def _sign(self, method, path, params, headers):
        """Shared Key signature of the Blob service."""
        lower = {k.lower(): str(v) for k, v in headers.items()}
        length = lower.get('content-length', '')
        fields = [
            method, lower.get('content-encoding', ''), lower.get('content-language', ''),
            '' if length == '0' else length, lower.get('content-md5', ''), lower.get('content-type', ''),
            '', lower.get('if-modified-since', ''), lower.get('if-match', ''), lower.get('if-none-match', ''),
            lower.get('if-unmodified-since', ''), lower.get('range', ''),
        ]
        canonical_headers = ''.join(
            '%s:%s\n' % (k, lower[k].strip()) for k in sorted(lower) if k.startswith('x-ms-'))
        resource = '/%s%s' % (self.account, path)
        grouped = {}
        for k, v in params:
            grouped.setdefault(k.lower(), []).append(v)
        for k in sorted(grouped):
            resource += '\n%s:%s' % (k, ','.join(sorted(grouped[k])))
        to_sign = '\n'.join(fields) + '\n' + canonical_headers + resource
        signature = base64.b64encode(hmac.new(self.account_key, to_sign.encode('utf-8'), hashlib.sha256).digest())
        return 'SharedKey %s:%s' % (self.account, signature.decode())

    def request(self, method, blob='', params=None, headers=None, data=b'', stream=False, expected=(200, 201)):
        path = self._path(blob)
        params = list((params or {}).items())
        headers = dict(headers or {})
        headers['x-ms-date'] = formatdate(usegmt=True)
        headers['x-ms-version'] = API_VERSION
        headers['Content-Length'] = str(len(data or b''))
        if self.account_key:
            headers['Authorization'] = self._sign(method, path, params, headers)
        else:
            params += self.sas
        query = '&'.join('%s=%s' % (quote(str(k), safe='-_.~'), quote(str(v), safe='-_.~')) for k, v in params)
        url = urlsplit(self.endpoint)._replace(path=path, query=query).geturl()
        response = self.session.request(method, url, headers=headers, data=data or None, stream=stream,
                                        timeout=TIMEOUT, allow_redirects=False)
        if response.status_code not in expected:
            text = _error_text(response) if not stream else response.reason
            response.close()
            raise AzureError('%s %s: HTTP %s %s' % (method, blob or self.container, response.status_code, text))
        return response

    @staticmethod
    def _md5(data):
        return base64.b64encode(hashlib.md5(data, usedforsecurity=False).digest()).decode()

    def put_blob(self, blob, data, metadata=None):
        headers = {'x-ms-blob-type': 'BlockBlob', 'Content-MD5': self._md5(data),
                   'Content-Type': 'application/octet-stream'}
        headers.update({'x-ms-meta-' + k: v for k, v in (metadata or {}).items()})
        return self.request('PUT', blob, headers=headers, data=data)

    def head_blob(self, blob):
        response = self.request('HEAD', blob, expected=(200,))
        return {
            'size': int(response.headers.get('Content-Length', -1)),
            'md5': response.headers.get('Content-MD5') or '',
            'metadata': {k[len('x-ms-meta-'):].lower(): v for k, v in response.headers.items()
                         if k.lower().startswith('x-ms-meta-')},
        }

    def delete_blob(self, blob):
        self.request('DELETE', blob, headers={'x-ms-delete-snapshots': 'include'}, expected=(202,))

    def get_blob(self, blob):
        return self.request('GET', blob, stream=True, expected=(200,))

    def upload_file(self, blob, fileobj, size, md5_hex, metadata=None):
        """One Put Blob for a small file, blocks and a block list otherwise. A block list
        that is never committed is discarded by the service."""
        block_size = block_size_for(size)
        if size <= block_size:
            data = fileobj.read()
            if len(data) != size:
                raise AzureError("Local backup file changed size during the upload.")
            self.put_blob(blob, data, metadata)
            return
        ids = []
        sent = 0
        while sent < size:
            data = fileobj.read(min(block_size, size - sent))
            if not data:
                raise AzureError("Local backup file is shorter than expected.")
            block_id = base64.b64encode(b'ombk-%06d' % len(ids)).decode()
            self.request('PUT', blob, params={'comp': 'block', 'blockid': block_id},
                         headers={'Content-MD5': self._md5(data)}, data=data)
            ids.append(block_id)
            sent += len(data)
        body = '<?xml version="1.0" encoding="utf-8"?><BlockList>%s</BlockList>' % ''.join(
            '<Latest>%s</Latest>' % block_id for block_id in ids)
        headers = {'x-ms-blob-content-md5': base64.b64encode(bytes.fromhex(md5_hex)).decode(),
                   'x-ms-blob-content-type': 'application/octet-stream', 'Content-Type': 'application/xml'}
        headers.update({'x-ms-meta-' + k: v for k, v in (metadata or {}).items()})
        self.request('PUT', blob, params={'comp': 'blocklist'}, headers=headers, data=body.encode())
