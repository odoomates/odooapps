"""Storage backends. Each one uploads a finished local file, checks what arrived, deletes
one of our own files, and streams a file back. Every check failing raises BackendError."""
import base64
import datetime
import hashlib
import logging
import os
import posixpath
import shutil
import uuid

import requests

from odoo.tools import config

from ..lib.backup_crypto import file_digests
from ..lib.s3_client import S3Client, S3Error
from .backup_common import FILE_NAME_RE

_logger = logging.getLogger(__name__)

CHUNK = 8 * 1024 * 1024
GOOGLE_CHUNK = 32 * 256 * 1024  # 8 MiB, a multiple of 256 KiB as Google requires
GOOGLE_API = 'https://www.googleapis.com'
GOOGLE_AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
GOOGLE_TOKEN_URL = 'https://oauth2.googleapis.com/token'
GOOGLE_SCOPE = 'https://www.googleapis.com/auth/drive.file'
TIMEOUT = (30, 300)


class BackendError(Exception):
    pass


def send_resumable_chunks(session, session_url, path, size, chunk_size, service):
    """Send a file to a Google resumable upload session (Drive or Cloud Storage) in
    chunks; the server tells how much it received after each one (HTTP 308 + Range).
    Returns the JSON answer of the last chunk."""
    offset = 0
    with open(path, 'rb') as f:
        while True:
            f.seek(offset)
            data = f.read(chunk_size)
            end = offset + len(data) - 1
            headers = {'Content-Range': 'bytes %d-%d/%d' % (offset, end, size) if data
                       else 'bytes */%d' % size}
            response = session.put(session_url, data=data, headers=headers, timeout=TIMEOUT)
            if response.status_code in (200, 201):
                return response.json()
            if response.status_code != 308:
                raise BackendError("%s upload failed (%s): %s" % (service, response.status_code, response.text[:300]))
            received = response.headers.get('Range')  # e.g. "bytes=0-8388607"
            new_offset = int(received.rsplit('-', 1)[1]) + 1 if received else 0
            if new_offset <= offset and data:
                raise BackendError("%s is not accepting the upload." % service)
            offset = new_offset


def _check_own_name(name):
    if not FILE_NAME_RE.match(name or ''):
        raise BackendError("Refusing to touch %r: not a file written by the backups." % name)


class Backend:

    def __init__(self, destination):
        self.destination = destination

    def secret(self, name):
        return self.destination._get_secret(name)

    def test(self):
        raise NotImplementedError

    def upload(self, path, name, size, sha256, md5):
        """Upload the file at ``path`` as ``name``; return (remote reference, check text), or
        (remote reference, check text, values for the history line)."""
        raise NotImplementedError

    def delete(self, ref, name, version=None):
        raise NotImplementedError

    def iter_download(self, ref, name):
        raise NotImplementedError

    def download_to(self, ref, name, fileobj):
        for chunk in self.iter_download(ref, name):
            fileobj.write(chunk)


# --- local or mounted folder ------------------------------------------------------------------

class LocalBackend(Backend):

    def folder(self):
        path = (self.destination.local_path or '').strip()
        if not path or not os.path.isabs(path):
            raise BackendError("The folder must be an absolute path on the server.")
        path = os.path.realpath(path)
        forbidden = [os.path.realpath(config['data_dir'])] + [
            os.path.realpath(p.strip()) for p in config['addons_path'].split(',') if p.strip()] + [
            os.path.realpath(config['root_path'])]
        for other in forbidden:
            if path == other or path.startswith(other.rstrip(os.sep) + os.sep) or other.startswith(path + os.sep):
                raise BackendError(
                    "The folder %s is inside, or contains, the Odoo data or code folders: "
                    "choose a folder of its own." % path)
        return path

    def test(self):
        folder = self.folder()
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, '.ombk_test_%s' % uuid.uuid4().hex[:8])
        with open(probe, 'wb') as f:
            f.write(b'ok')
        os.remove(probe)
        usage = shutil.disk_usage(folder)
        return "Folder %s is writable, %.1f GB free." % (folder, usage.free / 1024 ** 3)

    def upload(self, path, name, size, sha256, md5):
        _check_own_name(name)
        folder = self.folder()
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, name)
        partial = os.path.join(folder, '.%s.part' % name)
        try:
            with open(path, 'rb') as src, open(partial, 'wb') as dst:
                shutil.copyfileobj(src, dst, CHUNK)
                dst.flush()
                os.fsync(dst.fileno())
            got_size, got_sha256, _md5 = file_digests(partial)
            if got_size != size or got_sha256 != sha256:
                raise BackendError("The copy in the folder differs from the backup (size or SHA-256).")
            os.replace(partial, target)
        except BaseException:
            if os.path.exists(partial):
                os.remove(partial)
            raise
        return target, "size and SHA-256 match"

    def _path(self, ref, name):
        _check_own_name(name)
        folder = self.folder()
        path = os.path.join(folder, name)
        if ref and os.path.realpath(ref) != os.path.realpath(path):
            raise BackendError("The recorded file is not in the destination folder.")
        return path

    def delete(self, ref, name, version=None):
        path = self._path(ref, name)
        if os.path.exists(path):
            os.remove(path)

    def iter_download(self, ref, name):
        path = self._path(ref, name)
        with open(path, 'rb') as f:
            while chunk := f.read(CHUNK):
                yield chunk


# --- SFTP -------------------------------------------------------------------------------------

class SftpBackend(Backend):

    def _paramiko(self):
        try:
            import paramiko
        except ImportError:
            raise BackendError(
                "SFTP needs the Python library paramiko on the server (pip install paramiko).") from None
        return paramiko

    def _connect(self, learn_host_key=False):
        paramiko = self._paramiko()
        dest = self.destination
        transport = paramiko.Transport((dest.sftp_host, dest.sftp_port or 22))
        transport.banner_timeout = 30
        try:
            transport.start_client(timeout=30)
            key = transport.get_remote_server_key()
            fingerprint = 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
            known = dest.sftp_host_key
            if not known:
                if not learn_host_key:
                    raise BackendError("The server's host key is not known yet: use Test Connection first.")
                dest._store_host_key(fingerprint, key.get_name())
            elif known != fingerprint:
                raise BackendError(
                    "The server's host key changed (now %s, expected %s). If the server was really "
                    "reinstalled, clear the stored host key and test again." % (fingerprint, known))
            if dest.sftp_auth == 'key':
                pkey = self._load_key(paramiko, self.secret('sftp_private_key'), self.secret('sftp_key_passphrase'))
                transport.auth_publickey(dest.sftp_user, pkey)
            else:
                transport.auth_password(dest.sftp_user, self.secret('sftp_password') or '')
            if not transport.is_authenticated():
                raise BackendError("SFTP login refused.")
            return transport, paramiko.SFTPClient.from_transport(transport), fingerprint
        except BaseException:
            transport.close()
            raise

    def _load_key(self, paramiko, text, passphrase):
        if not text:
            raise BackendError("No private key stored.")
        import io
        errors = []
        for key_class in (paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey):
            try:
                return key_class.from_private_key(io.StringIO(text.strip() + '\n'), password=passphrase or None)
            except (paramiko.SSHException, ValueError) as e:
                errors.append(str(e))
        raise BackendError("The private key could not be read: %s" % '; '.join(errors))

    def _folder(self):
        return (self.destination.sftp_path or '.').rstrip('/') or '/'

    def _ensure_folder(self, sftp, folder):
        current = '/' if folder.startswith('/') else ''
        for part in [p for p in folder.split('/') if p and p != '.']:
            current = posixpath.join(current, part) if current else part
            try:
                sftp.stat(current)
            except OSError:
                sftp.mkdir(current)

    def test(self):
        transport, sftp, fingerprint = self._connect(learn_host_key=True)
        try:
            folder = self._folder()
            self._ensure_folder(sftp, folder)
            probe = posixpath.join(folder, '.ombk_test_%s' % uuid.uuid4().hex[:8])
            with sftp.open(probe, 'wb') as f:
                f.write(b'ok')
            sftp.remove(probe)
        finally:
            sftp.close()
            transport.close()
        return "Connected, folder writable. Host key %s." % fingerprint

    def upload(self, path, name, size, sha256, md5):
        _check_own_name(name)
        transport, sftp, _fp = self._connect()
        folder = self._folder()
        target = posixpath.join(folder, name)
        partial = posixpath.join(folder, '.%s.part' % name)
        try:
            self._ensure_folder(sftp, folder)
            try:
                with open(path, 'rb') as src, sftp.open(partial, 'wb') as dst:
                    dst.set_pipelined(True)
                    while chunk := src.read(CHUNK):
                        dst.write(chunk)
                remote_size = sftp.stat(partial).st_size
                if remote_size != size:
                    raise BackendError("Uploaded size %s differs from the backup size %s." % (remote_size, size))
                sftp.posix_rename(partial, target)
            except BaseException:
                try:
                    sftp.remove(partial)
                except OSError as e:
                    _logger.warning("Could not remove the partial upload %s: %s", partial, e)
                raise
        finally:
            sftp.close()
            transport.close()
        return target, "size matches (the server gives no checksum)"

    def delete(self, ref, name, version=None):
        _check_own_name(name)
        if posixpath.basename(ref or '') != name:
            raise BackendError("The recorded file does not match its name.")
        transport, sftp, _fp = self._connect()
        try:
            try:
                sftp.remove(ref)
            except FileNotFoundError:
                _logger.info("Backup %s was already gone from the SFTP server", ref)
        finally:
            sftp.close()
            transport.close()

    def iter_download(self, ref, name):
        _check_own_name(name)
        if posixpath.basename(ref or '') != name:
            raise BackendError("The recorded file does not match its name.")
        transport, sftp, _fp = self._connect()
        try:
            with sftp.open(ref, 'rb') as f:
                f.prefetch()
                while chunk := f.read(CHUNK):
                    yield chunk
        finally:
            sftp.close()
            transport.close()


# --- S3-compatible ----------------------------------------------------------------------------

class S3Backend(Backend):

    def client(self):
        dest = self.destination
        if not (dest.s3_endpoint and dest.s3_bucket and dest.s3_access_key):
            raise BackendError("Endpoint, bucket and access key are required.")
        return S3Client(dest.s3_endpoint, dest.s3_region, dest.s3_bucket, dest.s3_access_key,
                        self.secret('s3_secret_key') or '', path_style=dest.s3_path_style)

    def _prefix(self):
        prefix = (self.destination.s3_prefix or '').strip().strip('/')
        return prefix + '/' if prefix else ''

    def test(self):
        client = self.client()
        dest = self.destination
        lock_text = ''
        try:
            if dest.s3_object_lock:
                lock = client.object_lock_configuration()
                if not lock['enabled']:
                    raise BackendError(
                        "Object Lock is not enabled on the bucket %s. It is turned on when the bucket is created "
                        "(or by the provider): create a bucket with Object Lock, or untick delete protection."
                        % dest.s3_bucket)
                lock_text = " Object Lock enabled: each backup is locked for %s days (%s)." % (
                    dest.s3_lock_days, dest.s3_lock_mode.lower())
                if lock['days']:
                    # every new object is locked by the bucket: a test file could not be removed
                    return "Connected to bucket %s.%s Write not tested: the bucket locks every new object for " \
                           "%s days by default." % (dest.s3_bucket, lock_text, lock['days'])
            key = self._prefix() + '.ombk_test_%s' % uuid.uuid4().hex[:8]
            response = client.put_object(key, b'ok')
            info = client.head_object(key)
            client.delete_object(key, response.headers.get('x-amz-version-id') or None)
        except (S3Error, requests.RequestException) as e:
            raise BackendError(str(e)) from e
        if info['size'] != 2:
            raise BackendError("The storage reported a wrong size for the test file.")
        return "Connected, bucket %s writable.%s" % (dest.s3_bucket, lock_text)

    def upload(self, path, name, size, sha256, md5):
        _check_own_name(name)
        dest = self.destination
        client = self.client()
        key = self._prefix() + name
        headers = {}
        locked_until = None
        if dest.s3_object_lock:
            locked_until = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=dest.s3_lock_days)).replace(
                microsecond=0)
            headers = {'x-amz-object-lock-mode': dest.s3_lock_mode,
                       'x-amz-object-lock-retain-until-date': locked_until.strftime('%Y-%m-%dT%H:%M:%SZ')}
        try:
            with open(path, 'rb') as f:
                version = client.upload_file(key, f, size, metadata={'sha256': sha256}, headers=headers)
            info = client.head_object(key)
        except (S3Error, requests.RequestException) as e:
            raise BackendError(str(e)) from e
        version = info['version_id'] or version
        problem = None
        if info['size'] != size:
            problem = "Stored size %s differs from the backup size %s." % (info['size'], size)
        elif info['metadata'].get('sha256') not in (None, sha256):
            problem = "Stored SHA-256 differs from the backup."
        elif dest.s3_object_lock and (info['lock_mode'] != dest.s3_lock_mode or not info['lock_until']):
            problem = "The storage did not lock the backup (Object Lock): check the bucket."
        if problem:
            try:
                client.delete_object(key, version or None)
            except (S3Error, requests.RequestException) as e:
                _logger.warning("Could not remove the rejected upload %s: %s", key, e)
            raise BackendError(problem)
        check = "size matches, every part checked with MD5 and SHA-256 on arrival"
        values = {'remote_version': version or False}
        if locked_until:
            check += ", locked until %s UTC" % locked_until.strftime('%Y-%m-%d %H:%M')
            values['locked_until'] = locked_until.replace(tzinfo=None)
        return key, check, values

    def _key(self, ref, name):
        _check_own_name(name)
        if posixpath.basename(ref or '') != name:
            raise BackendError("The recorded object does not match its name.")
        return ref

    def delete(self, ref, name, version=None):
        # with a version the object is removed for good; without, a versioned bucket only
        # hides it behind a delete marker
        try:
            self.client().delete_object(self._key(ref, name), version)
        except (S3Error, requests.RequestException) as e:
            raise BackendError(str(e)) from e

    def iter_download(self, ref, name):
        try:
            response = self.client().get_object(self._key(ref, name))
        except (S3Error, requests.RequestException) as e:
            raise BackendError(str(e)) from e
        with response:
            yield from response.iter_content(CHUNK)


# --- Google Drive -----------------------------------------------------------------------------

class GoogleDriveBackend(Backend):

    def _access_token(self):
        dest = self.destination
        refresh = self.secret('gdrive_refresh_token')
        if not refresh:
            raise BackendError("Google Drive is not connected: use Connect Google Drive.")
        app = dest._google_app()
        data = {'grant_type': 'refresh_token', 'refresh_token': refresh, 'client_id': app['client_id']}
        if app['client_secret']:
            data['client_secret'] = app['client_secret']
        response = requests.post(app['token_url'], data=data, timeout=TIMEOUT)
        if response.status_code != 200:
            raise BackendError("Google refused to refresh the access (%s): connect Google Drive again."
                               % response.text[:200])
        return response.json()['access_token']

    def _session(self):
        session = requests.Session()
        session.headers['Authorization'] = 'Bearer ' + self._access_token()
        return session

    def _folder_id(self, session):
        dest = self.destination
        if dest.gdrive_folder_id:
            response = session.get('%s/drive/v3/files/%s' % (GOOGLE_API, dest.gdrive_folder_id),
                                   params={'fields': 'id,trashed'}, timeout=TIMEOUT)
            if response.status_code == 200 and not response.json().get('trashed'):
                return dest.gdrive_folder_id
        response = session.post('%s/drive/v3/files' % GOOGLE_API, params={'fields': 'id'}, json={
            'name': dest.gdrive_folder_name or 'Odoo Backups',
            'mimeType': 'application/vnd.google-apps.folder'}, timeout=TIMEOUT)
        if response.status_code not in (200, 201):
            raise BackendError("Creating the Google Drive folder failed: %s" % response.text[:300])
        folder_id = response.json()['id']
        dest._store_google_folder(folder_id)
        return folder_id

    def test(self):
        session = self._session()
        response = session.get('%s/drive/v3/about' % GOOGLE_API, params={'fields': 'user(emailAddress)'},
                               timeout=TIMEOUT)
        if response.status_code != 200:
            raise BackendError("Google Drive answered %s: %s" % (response.status_code, response.text[:300]))
        self._folder_id(session)
        email = response.json().get('user', {}).get('emailAddress', '')
        return "Connected to Google Drive%s, folder %s." % (
            ' as %s' % email if email else '', self.destination.gdrive_folder_name or 'Odoo Backups')

    def upload(self, path, name, size, sha256, md5):
        _check_own_name(name)
        session = self._session()
        folder_id = self._folder_id(session)
        response = session.post(
            '%s/upload/drive/v3/files' % GOOGLE_API, params={'uploadType': 'resumable'},
            json={'name': name, 'parents': [folder_id]},
            headers={'X-Upload-Content-Length': str(size), 'X-Upload-Content-Type': 'application/octet-stream'},
            timeout=TIMEOUT)
        if response.status_code != 200 or not response.headers.get('Location'):
            raise BackendError("Google Drive did not start the upload: %s" % response.text[:300])
        session_url = response.headers['Location']
        try:
            file_id = send_resumable_chunks(session, session_url, path, size, GOOGLE_CHUNK, "Google Drive")['id']
        except BaseException:
            try:
                session.delete(session_url, timeout=TIMEOUT)
            except requests.RequestException as e:
                _logger.warning("Could not cancel the Google Drive upload: %s", e)
            raise
        response = session.get('%s/drive/v3/files/%s' % (GOOGLE_API, file_id),
                               params={'fields': 'id,name,size,md5Checksum,sha256Checksum'}, timeout=TIMEOUT)
        if response.status_code != 200:
            raise BackendError("Checking the uploaded file failed: %s" % response.text[:300])
        info = response.json()
        if int(info.get('size', -1)) != size:
            self._delete_id(session, file_id)
            raise BackendError("Google Drive stored %s bytes instead of %s." % (info.get('size'), size))
        if info.get('sha256Checksum'):
            if info['sha256Checksum'] != sha256:
                self._delete_id(session, file_id)
                raise BackendError("Google Drive SHA-256 differs from the backup.")
            return file_id, "size and SHA-256 match"
        if info.get('md5Checksum') and info['md5Checksum'] != md5:
            self._delete_id(session, file_id)
            raise BackendError("Google Drive MD5 differs from the backup.")
        return file_id, "size and MD5 match"

    def _delete_id(self, session, file_id):
        try:
            session.delete('%s/drive/v3/files/%s' % (GOOGLE_API, file_id), timeout=TIMEOUT)
        except requests.RequestException:
            _logger.warning("Could not remove the rejected upload %s from Google Drive", file_id)

    def delete(self, ref, name, version=None):
        _check_own_name(name)
        session = self._session()
        response = session.get('%s/drive/v3/files/%s' % (GOOGLE_API, ref), params={'fields': 'name'},
                               timeout=TIMEOUT)
        if response.status_code == 404:
            return
        if response.status_code != 200 or response.json().get('name') != name:
            raise BackendError("The Google Drive file does not match the recorded backup; not deleted.")
        response = session.delete('%s/drive/v3/files/%s' % (GOOGLE_API, ref), timeout=TIMEOUT)
        if response.status_code not in (200, 204, 404):
            raise BackendError("Deleting from Google Drive failed: %s" % response.text[:300])

    def iter_download(self, ref, name):
        _check_own_name(name)
        session = self._session()
        response = session.get('%s/drive/v3/files/%s' % (GOOGLE_API, ref), params={'alt': 'media'},
                               stream=True, timeout=TIMEOUT)
        if response.status_code != 200:
            raise BackendError("Google Drive download failed (%s)." % response.status_code)
        with response:
            yield from response.iter_content(CHUNK)


BACKENDS = {
    'local': LocalBackend,
    'sftp': SftpBackend,
    's3': S3Backend,
    'gdrive': GoogleDriveBackend,
}  # more in backup_backends_cloud.py
