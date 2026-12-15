"""More storage backends: WebDAV, Dropbox, OneDrive, Azure Blob and Google Cloud Storage
with a service account. Same contract as backup_backends.Backend."""
import base64
import hashlib
import json
import logging
import re
import time
import uuid
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote, urlsplit

import requests

from ..lib.azure_client import AzureBlobClient, AzureError
from ..lib.cloud_hashes import dropbox_content_hash, quickxor_hash
from .backup_backends import (
    BACKENDS,
    CHUNK,
    GOOGLE_TOKEN_URL,
    TIMEOUT,
    Backend,
    BackendError,
    _check_own_name,
    send_resumable_chunks,
)

_logger = logging.getLogger(__name__)

WEBDAV_CHUNK = 32 * 1024 * 1024
DROPBOX_API = 'https://api.dropboxapi.com'
DROPBOX_CONTENT = 'https://content.dropboxapi.com'
DROPBOX_CHUNK = 8 * 1024 * 1024  # a multiple of 4 MiB, as Dropbox requires
GRAPH_API = 'https://graph.microsoft.com/v1.0'
ONEDRIVE_CHUNK = 32 * 320 * 1024  # 10 MiB, a multiple of 320 KiB, as OneDrive requires
GCS_API = 'https://storage.googleapis.com'
GCS_SCOPE = 'https://www.googleapis.com/auth/devstorage.read_write'
GCS_CHUNK = 32 * 256 * 1024
DAV_NS = '{DAV:}'


def _probe_name():
    return '.ombk_test_%s' % uuid.uuid4().hex[:8]


# --- WebDAV (Nextcloud, ownCloud, Synology, QNAP...) ---------------------------------------------

class WebdavBackend(Backend):

    def _session(self):
        session = requests.Session()
        session.auth = (self.destination.webdav_user or '', self.secret('webdav_password') or '')
        return session

    def _folder_url(self):
        url = (self.destination.webdav_url or '').strip()
        if not url.startswith(('https://', 'http://')):
            raise BackendError("Enter the WebDAV folder address, starting with https://.")
        return url.rstrip('/') + '/'

    def _file_url(self, name):
        return self._folder_url() + quote(name)

    def _nextcloud_uploads(self):
        """Nextcloud/ownCloud chunked upload folder of the user, when the address is one of
        their WebDAV file addresses (…/remote.php/dav/files/<user>/…)."""
        match = re.match(r'^(.*/remote\.php/dav)/files/([^/]+)/', self._folder_url())
        return '%s/uploads/%s' % match.groups() if match else None

    def _ensure_folder(self, session):
        folder = self._folder_url()
        response = session.request('PROPFIND', folder, headers={'Depth': '0'}, timeout=TIMEOUT)
        if response.status_code == 207:
            return
        if response.status_code == 404:
            response = session.request('MKCOL', folder, timeout=TIMEOUT)
            if response.status_code in (201, 405):
                return
            if response.status_code == 409:
                raise BackendError("The parent of the WebDAV folder does not exist.")
        if response.status_code == 401:
            raise BackendError("WebDAV login refused (user or password).")
        raise BackendError("WebDAV folder not usable (HTTP %s)." % response.status_code)

    def _properties(self, session, url):
        body = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop>'
                '<d:getcontentlength/></d:prop></d:propfind>')
        response = session.request('PROPFIND', url, data=body, timeout=TIMEOUT,
                                   headers={'Depth': '0', 'Content-Type': 'application/xml'})
        if response.status_code != 207:
            raise BackendError("The uploaded file cannot be found on the WebDAV server (HTTP %s)."
                               % response.status_code)
        length = ET.fromstring(response.content).findtext('.//%sgetcontentlength' % DAV_NS)
        return int(length) if length and length.strip().isdigit() else -1

    def test(self):
        session = self._session()
        self._ensure_folder(session)
        url = self._file_url(_probe_name())
        response = session.put(url, data=b'ok', timeout=TIMEOUT)
        if response.status_code not in (200, 201, 204):
            raise BackendError("Writing a test file failed (HTTP %s)." % response.status_code)
        size = self._properties(session, url)
        session.delete(url, timeout=TIMEOUT)
        if size not in (2, -1):
            raise BackendError("The server reported a wrong size for the test file.")
        kind = "Nextcloud/ownCloud, chunked uploads" if self._nextcloud_uploads() else "WebDAV"
        return "Connected (%s), folder writable." % kind

    def upload(self, path, name, size, sha256, md5):
        _check_own_name(name)
        session = self._session()
        self._ensure_folder(session)
        url = self._file_url(name)
        try:
            uploads = self._nextcloud_uploads()
            if uploads and size > WEBDAV_CHUNK:
                self._upload_chunked(session, uploads, url, path, size)
            else:
                with open(path, 'rb') as f:
                    response = session.put(url, data=f, timeout=TIMEOUT,
                                           headers={'Content-Type': 'application/octet-stream'})
                if response.status_code not in (200, 201, 204):
                    raise BackendError("WebDAV upload failed (HTTP %s): %s"
                                       % (response.status_code, response.text[:200]))
            stored_size = self._properties(session, url)
            if stored_size != size:
                raise BackendError("Stored size %s differs from the backup size %s." % (stored_size, size))
            # WebDAV servers compute no checksum of their own (Nextcloud only keeps the one a client
            # sends): the content is checked by reading it back, when chosen
            if self.destination.webdav_read_back:
                self._read_back(session, url, size, sha256)
                check = "size matches, read back: SHA-256 matches"
            else:
                check = "size matches (the server gives no checksum)"
        except BaseException:
            try:
                session.delete(url, timeout=TIMEOUT)
            except requests.RequestException as e:
                _logger.warning("Could not remove the failed WebDAV upload %s: %s", url, e)
            raise
        return url, check

    def _upload_chunked(self, session, uploads, url, path, size):
        """Nextcloud chunked upload: chunks into an upload folder, then one MOVE that
        assembles them at the target. Nothing appears at the target before the MOVE."""
        transfer = '%s/ombk-%s' % (uploads, uuid.uuid4().hex)
        headers = {'Destination': url, 'OC-Total-Length': str(size)}
        response = session.request('MKCOL', transfer, headers=headers, timeout=TIMEOUT)
        if response.status_code != 201:
            raise BackendError("Starting the chunked upload failed (HTTP %s)." % response.status_code)
        try:
            number = 1
            with open(path, 'rb') as f:
                while data := f.read(WEBDAV_CHUNK):
                    response = session.put('%s/%05d' % (transfer, number), data=data, headers=headers,
                                           timeout=TIMEOUT)
                    if response.status_code not in (201, 204):
                        raise BackendError("Chunk %s was refused (HTTP %s)." % (number, response.status_code))
                    number += 1
            response = session.request('MOVE', transfer + '/.file', timeout=TIMEOUT,
                                       headers=dict(headers, Overwrite='F'))
            if response.status_code not in (201, 204):
                raise BackendError("Assembling the chunks failed (HTTP %s): %s"
                                   % (response.status_code, response.text[:200]))
        except BaseException:
            try:
                session.delete(transfer, timeout=TIMEOUT)
            except requests.RequestException:
                _logger.warning("Could not remove the chunk folder %s", transfer)
            raise

    def _read_back(self, session, url, size, sha256):
        digest = hashlib.sha256()
        got = 0
        with session.get(url, stream=True, timeout=TIMEOUT) as response:
            if response.status_code != 200:
                raise BackendError("Reading the backup back failed (HTTP %s)." % response.status_code)
            for chunk in response.iter_content(CHUNK):
                digest.update(chunk)
                got += len(chunk)
        if got != size or digest.hexdigest() != sha256:
            raise BackendError("The file read back differs from the backup.")

    def _url(self, ref, name):
        _check_own_name(name)
        if not ref or unquote(urlsplit(ref).path.rsplit('/', 1)[-1]) != name or not ref.startswith(
                self._folder_url()):
            raise BackendError("The recorded file is not in the destination folder.")
        return ref

    def delete(self, ref, name, version=None):
        url = self._url(ref, name)
        response = self._session().delete(url, timeout=TIMEOUT)
        if response.status_code not in (200, 204, 404):
            raise BackendError("Deleting from WebDAV failed (HTTP %s)." % response.status_code)

    def iter_download(self, ref, name):
        url = self._url(ref, name)
        response = self._session().get(url, stream=True, timeout=TIMEOUT)
        if response.status_code != 200:
            response.close()
            raise BackendError("WebDAV download failed (HTTP %s)." % response.status_code)
        with response:
            yield from response.iter_content(CHUNK)


# --- OAuth storages: Dropbox and OneDrive --------------------------------------------------------

class OAuthBackend(Backend):

    service = ''

    def _access_token(self):
        dest = self.destination
        refresh = self.secret('cloud_refresh_token')
        if not refresh:
            raise BackendError("%s is not connected: use Connect." % self.service)
        app = dest._cloud_app()
        data = {'grant_type': 'refresh_token', 'refresh_token': refresh, 'client_id': app['client_id']}
        if app['client_secret']:
            data['client_secret'] = app['client_secret']
        if app.get('scope'):
            data['scope'] = app['scope']
        response = requests.post(app['token_url'], data=data, timeout=TIMEOUT)
        if response.status_code != 200:
            raise BackendError("%s refused to refresh the access (%s): connect again."
                               % (self.service, response.text[:200]))
        values = response.json()
        if values.get('refresh_token') and values['refresh_token'] != refresh:
            dest._store_cloud_refresh_token(values['refresh_token'])  # rotated by the provider
        return values['access_token']

    def _session(self):
        session = requests.Session()
        session.headers['Authorization'] = 'Bearer ' + self._access_token()
        return session

    def _folder(self):
        return (self.destination.cloud_folder or 'odoo-backups').strip().strip('/')


class DropboxBackend(OAuthBackend):

    service = 'Dropbox'

    def _path(self, name):
        return '/%s/%s' % (self._folder(), name)

    def _api(self, session, endpoint, args, ok=(200,)):
        response = session.post('%s/2/%s' % (DROPBOX_API, endpoint), json=args, timeout=TIMEOUT)
        if response.status_code not in ok:
            raise BackendError("Dropbox %s failed (%s): %s" % (endpoint, response.status_code, response.text[:300]))
        return response

    def _content(self, session, endpoint, args, data=b'', stream=False):
        return session.post('%s/2/%s' % (DROPBOX_CONTENT, endpoint), data=data, stream=stream, timeout=TIMEOUT,
                            headers={'Dropbox-API-Arg': json.dumps(args), 'Content-Type': 'application/octet-stream'})

    def account(self, session):
        response = session.post('%s/2/users/get_current_account' % DROPBOX_API, timeout=TIMEOUT)
        if response.status_code != 200:
            raise BackendError("Dropbox answered %s: %s" % (response.status_code, response.text[:300]))
        return response.json().get('email') or ''

    def test(self):
        session = self._session()
        email = self.account(session)
        response = self._api(session, 'files/create_folder_v2', {'path': '/' + self._folder()}, ok=(200, 409))
        if response.status_code == 409 and 'conflict' not in response.text:
            raise BackendError("Dropbox folder not usable: %s" % response.text[:300])
        response = self._content(session, 'files/upload', {'path': self._path(_probe_name()), 'mode': 'add',
                                                           'autorename': True, 'mute': True}, b'ok')
        if response.status_code != 200:
            raise BackendError("Writing a test file failed: %s" % response.text[:300])
        self._api(session, 'files/delete_v2', {'path': response.json()['id']})
        return "Connected to Dropbox%s, folder /%s writable." % (' as %s' % email if email else '', self._folder())

    def upload(self, path, name, size, sha256, md5):
        _check_own_name(name)
        session = self._session()
        target = self._path(name)
        with open(path, 'rb') as f:
            data = f.read(DROPBOX_CHUNK)
            response = self._content(session, 'files/upload_session/start', {'close': len(data) >= size}, data)
            if response.status_code != 200:
                raise BackendError("Dropbox did not start the upload: %s" % response.text[:300])
            session_id = response.json()['session_id']
            offset = len(data)
            while offset < size:
                data = f.read(DROPBOX_CHUNK)
                if not data:
                    raise BackendError("Local backup file is shorter than expected.")
                response = self._content(session, 'files/upload_session/append_v2', {
                    'cursor': {'session_id': session_id, 'offset': offset},
                    'close': offset + len(data) >= size}, data)
                if response.status_code != 200:
                    raise BackendError("Dropbox upload failed at %s bytes: %s" % (offset, response.text[:300]))
                offset += len(data)
        response = self._content(session, 'files/upload_session/finish', {
            'cursor': {'session_id': session_id, 'offset': offset},
            'commit': {'path': target, 'mode': 'add', 'autorename': False, 'mute': True}})
        if response.status_code != 200:
            raise BackendError("Dropbox did not finish the upload: %s" % response.text[:300])
        meta = response.json()
        problem = None
        if int(meta.get('size', -1)) != size:
            problem = "Dropbox stored %s bytes instead of %s." % (meta.get('size'), size)
        elif meta.get('content_hash') != dropbox_content_hash(path):
            problem = "Dropbox content hash differs from the backup."
        if problem:
            self._api(session, 'files/delete_v2', {'path': meta['id']}, ok=(200, 409))
            raise BackendError(problem)
        return meta['id'], "size and Dropbox content hash (SHA-256 based) match"

    def _check_ref(self, session, ref, name):
        _check_own_name(name)
        response = self._api(session, 'files/get_metadata', {'path': ref}, ok=(200, 409))
        if response.status_code == 409:
            return False
        if response.json().get('name') != name:
            raise BackendError("The Dropbox file does not match the recorded backup; not touched.")
        return True

    def delete(self, ref, name, version=None):
        session = self._session()
        if self._check_ref(session, ref, name):
            self._api(session, 'files/delete_v2', {'path': ref}, ok=(200, 409))

    def iter_download(self, ref, name):
        session = self._session()
        if not self._check_ref(session, ref, name):
            raise BackendError("The backup is no longer in Dropbox.")
        response = self._content(session, 'files/download', {'path': ref}, stream=True)
        if response.status_code != 200:
            response.close()
            raise BackendError("Dropbox download failed (%s)." % response.status_code)
        with response:
            yield from response.iter_content(CHUNK)


class OneDriveBackend(OAuthBackend):

    service = 'OneDrive'

    def _root(self):
        return 'me/drive/special/approot' if self.destination.onedrive_access == 'app' else 'me/drive/root'

    def _item_url(self, name):
        return '%s/%s:/%s/%s:' % (GRAPH_API, self._root(), quote(self._folder()), quote(name))

    def account(self, session):
        response = session.get('%s/me' % GRAPH_API, params={'$select': 'userPrincipalName,mail'}, timeout=TIMEOUT)
        if response.status_code != 200:
            raise BackendError("OneDrive answered %s: %s" % (response.status_code, response.text[:300]))
        info = response.json()
        return info.get('mail') or info.get('userPrincipalName') or ''

    def test(self):
        session = self._session()
        email = self.account(session)
        response = session.put(self._item_url(_probe_name()) + '/content', data=b'ok', timeout=TIMEOUT,
                               headers={'Content-Type': 'application/octet-stream'})
        if response.status_code not in (200, 201):
            raise BackendError("Writing a test file failed (%s): %s" % (response.status_code, response.text[:300]))
        session.delete('%s/me/drive/items/%s' % (GRAPH_API, response.json()['id']), timeout=TIMEOUT)
        return "Connected to OneDrive%s, folder %s writable." % (' as %s' % email if email else '', self._folder())

    def upload(self, path, name, size, sha256, md5):
        _check_own_name(name)
        session = self._session()
        response = session.post(self._item_url(name) + '/createUploadSession', timeout=TIMEOUT,
                                json={'item': {'@microsoft.graph.conflictBehavior': 'fail'}})
        if response.status_code != 200 or not response.json().get('uploadUrl'):
            raise BackendError("OneDrive did not start the upload: %s" % response.text[:300])
        upload_url = response.json()['uploadUrl']
        try:
            item = self._send(upload_url, path, size)
        except BaseException:
            try:
                requests.delete(upload_url, timeout=TIMEOUT)
            except requests.RequestException as e:
                _logger.warning("Could not cancel the OneDrive upload: %s", e)
            raise
        hashes = (item.get('file') or {}).get('hashes') or {}
        problem = None
        check = "size matches"
        if int(item.get('size', -1)) != size:
            problem = "OneDrive stored %s bytes instead of %s." % (item.get('size'), size)
        elif hashes.get('sha256Hash'):
            problem = hashes['sha256Hash'].lower() != sha256 and "OneDrive SHA-256 differs from the backup."
            check = "size and SHA-256 match"
        elif hashes.get('quickXorHash'):
            problem = hashes['quickXorHash'] != quickxor_hash(path) and "OneDrive hash differs from the backup."
            check = "size and OneDrive hash (quickXorHash) match"
        if problem:
            session.delete('%s/me/drive/items/%s' % (GRAPH_API, item['id']), timeout=TIMEOUT)
            raise BackendError(problem)
        return item['id'], check

    def _send(self, upload_url, path, size):
        """Chunks to the upload session; the session address carries its own authorization."""
        offset = 0
        with open(path, 'rb') as f:
            while True:
                f.seek(offset)
                data = f.read(ONEDRIVE_CHUNK)
                if not data:
                    raise BackendError("OneDrive did not confirm the upload.")
                response = requests.put(upload_url, data=data, timeout=TIMEOUT, headers={
                    'Content-Range': 'bytes %d-%d/%d' % (offset, offset + len(data) - 1, size)})
                if response.status_code in (200, 201):
                    return response.json()
                if response.status_code != 202:
                    raise BackendError("OneDrive upload failed (%s): %s"
                                       % (response.status_code, response.text[:300]))
                ranges = response.json().get('nextExpectedRanges') or []
                new_offset = int(ranges[0].split('-')[0]) if ranges else offset + len(data)
                if new_offset <= offset:
                    raise BackendError("OneDrive is not accepting the upload.")
                offset = new_offset

    def _check_ref(self, session, ref, name):
        _check_own_name(name)
        response = session.get('%s/me/drive/items/%s' % (GRAPH_API, quote(ref or '', safe='')),
                               params={'$select': 'name'}, timeout=TIMEOUT)
        if response.status_code == 404:
            return False
        if response.status_code != 200 or response.json().get('name') != name:
            raise BackendError("The OneDrive file does not match the recorded backup; not touched.")
        return True

    def delete(self, ref, name, version=None):
        session = self._session()
        if self._check_ref(session, ref, name):
            response = session.delete('%s/me/drive/items/%s' % (GRAPH_API, quote(ref, safe='')), timeout=TIMEOUT)
            if response.status_code not in (204, 404):
                raise BackendError("Deleting from OneDrive failed: %s" % response.text[:300])

    def iter_download(self, ref, name):
        session = self._session()
        if not self._check_ref(session, ref, name):
            raise BackendError("The backup is no longer in OneDrive.")
        response = session.get('%s/me/drive/items/%s/content' % (GRAPH_API, quote(ref, safe='')), stream=True,
                               timeout=TIMEOUT)
        if response.status_code != 200:
            response.close()
            raise BackendError("OneDrive download failed (%s)." % response.status_code)
        with response:
            yield from response.iter_content(CHUNK)


# --- Azure Blob Storage --------------------------------------------------------------------------

class AzureBackend(Backend):

    def client(self):
        dest = self.destination
        try:
            if dest.azure_auth == 'sas':
                return AzureBlobClient(dest.azure_account, dest.azure_container,
                                       sas_token=self.secret('azure_sas_token'), endpoint=dest.azure_endpoint)
            return AzureBlobClient(dest.azure_account, dest.azure_container,
                                   account_key=self.secret('azure_account_key'), endpoint=dest.azure_endpoint)
        except (AzureError, ValueError) as e:
            raise BackendError(str(e)) from e

    def _prefix(self):
        prefix = (self.destination.azure_prefix or '').strip().strip('/')
        return prefix + '/' if prefix else ''

    def test(self):
        client = self.client()
        blob = self._prefix() + _probe_name()
        try:
            client.put_blob(blob, b'ok')
            info = client.head_blob(blob)
            client.delete_blob(blob)
        except (AzureError, requests.RequestException) as e:
            raise BackendError(str(e)) from e
        if info['size'] != 2:
            raise BackendError("The storage reported a wrong size for the test file.")
        return "Connected, container %s writable." % self.destination.azure_container

    def upload(self, path, name, size, sha256, md5):
        _check_own_name(name)
        client = self.client()
        blob = self._prefix() + name
        try:
            with open(path, 'rb') as f:
                client.upload_file(blob, f, size, md5, metadata={'sha256': sha256})
            info = client.head_blob(blob)
        except (AzureError, requests.RequestException) as e:
            raise BackendError(str(e)) from e
        expected_md5 = base64.b64encode(bytes.fromhex(md5)).decode()
        problem = None
        if info['size'] != size:
            problem = "Stored size %s differs from the backup size %s." % (info['size'], size)
        elif info['metadata'].get('sha256') != sha256 or (info['md5'] and info['md5'] != expected_md5):
            problem = "Stored checksum differs from the backup."
        if problem:
            try:
                client.delete_blob(blob)
            except (AzureError, requests.RequestException):
                _logger.warning("Could not remove the rejected upload %s", blob)
            raise BackendError(problem)
        return blob, "size matches, every block checked with MD5 on arrival"

    def _blob(self, ref, name):
        _check_own_name(name)
        if (ref or '').rsplit('/', 1)[-1] != name:
            raise BackendError("The recorded blob does not match its name.")
        return ref

    def delete(self, ref, name, version=None):
        try:
            self.client().delete_blob(self._blob(ref, name))
        except AzureError as e:
            if 'HTTP 404' not in str(e):
                raise BackendError(str(e)) from e
        except requests.RequestException as e:
            raise BackendError(str(e)) from e

    def iter_download(self, ref, name):
        try:
            response = self.client().get_blob(self._blob(ref, name))
        except (AzureError, requests.RequestException) as e:
            raise BackendError(str(e)) from e
        with response:
            yield from response.iter_content(CHUNK)


# --- Google Cloud Storage with a service account key ---------------------------------------------

def _b64url(data):
    return base64.urlsafe_b64encode(data).decode().rstrip('=')


class GcsBackend(Backend):

    def _key(self):
        try:
            key = json.loads(self.secret('gcs_key_json') or '')
        except ValueError:
            raise BackendError("Paste the JSON key of the service account.") from None
        if not isinstance(key, dict) or key.get('type') != 'service_account' or not (
                key.get('client_email') and key.get('private_key')):
            raise BackendError("This is not the JSON key of a service account.")
        return key

    def _access_token(self):
        from cryptography.hazmat.backends import default_backend
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        key = self._key()
        now = int(time.time())
        header = {'alg': 'RS256', 'typ': 'JWT'}
        if key.get('private_key_id'):
            header['kid'] = key['private_key_id']
        claims = {'iss': key['client_email'], 'scope': GCS_SCOPE, 'aud': GOOGLE_TOKEN_URL,
                  'iat': now, 'exp': now + 3600}
        unsigned = '%s.%s' % (_b64url(json.dumps(header).encode()), _b64url(json.dumps(claims).encode()))
        try:
            private_key = serialization.load_pem_private_key(key['private_key'].encode(), password=None,
                                                             backend=default_backend())
            signature = private_key.sign(unsigned.encode(), padding.PKCS1v15(), hashes.SHA256())
        except (ValueError, TypeError) as e:
            raise BackendError("The private key of the service account cannot be read: %s" % e) from None
        response = requests.post(GOOGLE_TOKEN_URL, timeout=TIMEOUT, data={
            'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
            'assertion': unsigned + '.' + _b64url(signature)})
        if response.status_code != 200:
            raise BackendError("Google refused the service account (%s): %s"
                               % (response.status_code, response.text[:300]))
        return response.json()['access_token']

    def _session(self):
        session = requests.Session()
        session.headers['Authorization'] = 'Bearer ' + self._access_token()
        return session

    def _bucket(self):
        bucket = (self.destination.gcs_bucket or '').strip()
        if not bucket:
            raise BackendError("Enter the bucket.")
        return quote(bucket, safe='')

    def _prefix(self):
        prefix = (self.destination.gcs_prefix or '').strip().strip('/')
        return prefix + '/' if prefix else ''

    def _object_url(self, key):
        return '%s/storage/v1/b/%s/o/%s' % (GCS_API, self._bucket(), quote(key, safe=''))

    def test(self):
        session = self._session()
        key = self._prefix() + _probe_name()
        response = session.post('%s/upload/storage/v1/b/%s/o' % (GCS_API, self._bucket()), data=b'ok',
                                params={'uploadType': 'media', 'name': key}, timeout=TIMEOUT,
                                headers={'Content-Type': 'application/octet-stream'})
        if response.status_code != 200:
            raise BackendError("Writing a test file failed (%s): %s" % (response.status_code, response.text[:300]))
        session.delete(self._object_url(key), timeout=TIMEOUT)
        return "Connected as %s, bucket %s writable." % (self._key()['client_email'], self.destination.gcs_bucket)

    def upload(self, path, name, size, sha256, md5):
        _check_own_name(name)
        session = self._session()
        key = self._prefix() + name
        response = session.post(
            '%s/upload/storage/v1/b/%s/o' % (GCS_API, self._bucket()), params={'uploadType': 'resumable'},
            json={'name': key, 'metadata': {'sha256': sha256}}, timeout=TIMEOUT,
            headers={'X-Upload-Content-Length': str(size), 'X-Upload-Content-Type': 'application/octet-stream'})
        if response.status_code != 200 or not response.headers.get('Location'):
            raise BackendError("Cloud Storage did not start the upload: %s" % response.text[:300])
        session_url = response.headers['Location']
        try:
            info = send_resumable_chunks(session, session_url, path, size, GCS_CHUNK, "Cloud Storage")
        except BaseException:
            try:
                session.delete(session_url, timeout=TIMEOUT)
            except requests.RequestException as e:
                _logger.warning("Could not cancel the Cloud Storage upload: %s", e)
            raise
        problem = None
        if int(info.get('size', -1)) != size:
            problem = "Cloud Storage stored %s bytes instead of %s." % (info.get('size'), size)
        elif info.get('md5Hash') != base64.b64encode(bytes.fromhex(md5)).decode():
            problem = "Cloud Storage MD5 differs from the backup."
        elif (info.get('metadata') or {}).get('sha256') != sha256:
            problem = "Cloud Storage did not keep the SHA-256 of the backup."
        if problem:
            session.delete(self._object_url(key), timeout=TIMEOUT)
            raise BackendError(problem)
        return key, "size and MD5 match"

    def _ref_key(self, ref, name):
        _check_own_name(name)
        if (ref or '').rsplit('/', 1)[-1] != name:
            raise BackendError("The recorded object does not match its name.")
        return ref

    def delete(self, ref, name, version=None):
        response = self._session().delete(self._object_url(self._ref_key(ref, name)), timeout=TIMEOUT)
        if response.status_code not in (200, 204, 404):
            raise BackendError("Deleting from Cloud Storage failed: %s" % response.text[:300])

    def iter_download(self, ref, name):
        response = self._session().get(self._object_url(self._ref_key(ref, name)), params={'alt': 'media'},
                                       stream=True, timeout=TIMEOUT)
        if response.status_code != 200:
            response.close()
            raise BackendError("Cloud Storage download failed (%s)." % response.status_code)
        with response:
            yield from response.iter_content(CHUNK)


BACKENDS.update({
    'webdav': WebdavBackend,
    'dropbox': DropboxBackend,
    'onedrive': OneDriveBackend,
    'azure': AzureBackend,
    'gcs': GcsBackend,
})

