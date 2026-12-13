"""Minimal S3-compatible client: AWS Signature Version 4 over ``requests``.

Works with AWS S3 and the S3-compatible services (Backblaze B2, Wasabi, Cloudflare R2,
MinIO, DigitalOcean Spaces, Hetzner, Scaleway, Google Cloud Storage with HMAC keys).
Every request carries the SHA-256 of its body and every part its Content-MD5, so the
storage refuses a part that arrives damaged.
"""
import base64
import datetime
import hashlib
import hmac
import logging
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlsplit

import requests

_logger = logging.getLogger(__name__)

TIMEOUT = (30, 300)
EMPTY_SHA256 = hashlib.sha256(b'').hexdigest()
MIN_PART_SIZE = 16 * 1024 * 1024
MAX_PARTS = 10000


class S3Error(Exception):
    pass


def _sign(key, msg):
    return hmac.new(key, msg.encode('utf-8'), hashlib.sha256).digest()


def _error_text(response):
    try:
        root = ET.fromstring(response.content)
        code = root.findtext('Code') or ''
        message = root.findtext('Message') or ''
        return ('%s %s' % (code, message)).strip() or response.reason
    except ET.ParseError:
        return response.reason or str(response.status_code)


def part_size_for(size):
    part = MIN_PART_SIZE
    while size / part > MAX_PARTS - 1:
        part *= 2
    return part


class S3Client:

    def __init__(self, endpoint, region, bucket, access_key, secret_key, path_style=True, session=None):
        endpoint = (endpoint or '').strip().rstrip('/')
        if not endpoint.startswith(('https://', 'http://')):
            endpoint = 'https://' + endpoint
        parts = urlsplit(endpoint)
        self.scheme = parts.scheme
        self.host = parts.netloc
        self.region = region or 'us-east-1'
        self.bucket = bucket
        self.access_key = access_key
        self.secret_key = secret_key
        self.path_style = path_style
        self.session = session or requests.Session()

    # --- signing -------------------------------------------------------------------------

    def _target(self, key):
        key_path = quote(key or '', safe='/-_.~')
        if self.path_style:
            bucket = quote(self.bucket, safe='')
            return self.host, ('/%s/%s' % (bucket, key_path)) if key else '/' + bucket
        return '%s.%s' % (self.bucket, self.host), '/' + key_path

    def request(self, method, key='', params=None, headers=None, data=b'', payload_sha256=None, stream=False,
                expected=(200,)):
        host, path = self._target(key)
        now = datetime.datetime.now(datetime.timezone.utc)
        amz_date = now.strftime('%Y%m%dT%H%M%SZ')
        day = now.strftime('%Y%m%d')
        if payload_sha256 is None:
            payload_sha256 = hashlib.sha256(data).hexdigest() if data else EMPTY_SHA256
        headers = dict(headers or {})
        headers.update({'host': host, 'x-amz-date': amz_date, 'x-amz-content-sha256': payload_sha256})
        params = params or {}
        query = '&'.join(
            '%s=%s' % (quote(str(k), safe='-_.~'), quote(str(v), safe='-_.~'))
            for k, v in sorted(params.items()))
        signed = sorted(k.lower() for k in headers)
        lower = {k.lower(): str(v).strip() for k, v in headers.items()}
        canonical_headers = ''.join('%s:%s\n' % (k, lower[k]) for k in signed)
        signed_headers = ';'.join(signed)
        canonical = '\n'.join([method, path, query, canonical_headers, signed_headers, payload_sha256])
        scope = '%s/%s/s3/aws4_request' % (day, self.region)
        to_sign = '\n'.join([
            'AWS4-HMAC-SHA256', amz_date, scope, hashlib.sha256(canonical.encode('utf-8')).hexdigest()])
        key_date = _sign(('AWS4' + self.secret_key).encode('utf-8'), day)
        key_signing = _sign(_sign(_sign(key_date, self.region), 's3'), 'aws4_request')
        signature = hmac.new(key_signing, to_sign.encode('utf-8'), hashlib.sha256).hexdigest()
        headers['Authorization'] = 'AWS4-HMAC-SHA256 Credential=%s/%s, SignedHeaders=%s, Signature=%s' % (
            self.access_key, scope, signed_headers, signature)
        url = '%s://%s%s%s' % (self.scheme, host, path, ('?' + query) if query else '')
        headers.pop('host')
        response = self.session.request(method, url, headers=headers, data=data or None, stream=stream,
                                        timeout=TIMEOUT, allow_redirects=False)
        if response.status_code not in expected:
            text = _error_text(response) if not stream else response.reason
            response.close()
            raise S3Error('%s %s: HTTP %s %s' % (method, key or self.bucket, response.status_code, text))
        return response

    # --- operations ----------------------------------------------------------------------

    def put_object(self, key, data, metadata=None, headers=None):
        headers = dict(headers or {})
        headers['Content-MD5'] = base64.b64encode(hashlib.md5(data, usedforsecurity=False).digest()).decode()
        for name, value in (metadata or {}).items():
            headers['x-amz-meta-' + name] = value
        return self.request('PUT', key, headers=headers, data=data)

    def head_object(self, key):
        response = self.request('HEAD', key)
        return {
            'size': int(response.headers.get('Content-Length', -1)),
            'etag': (response.headers.get('ETag') or '').strip('"'),
            'metadata': {k[len('x-amz-meta-'):].lower(): v for k, v in response.headers.items()
                         if k.lower().startswith('x-amz-meta-')},
            'version_id': response.headers.get('x-amz-version-id') or '',
            'lock_mode': response.headers.get('x-amz-object-lock-mode') or '',
            'lock_until': response.headers.get('x-amz-object-lock-retain-until-date') or '',
        }

    def delete_object(self, key, version_id=None):
        params = {'versionId': version_id} if version_id else None
        self.request('DELETE', key, params=params, expected=(200, 204))

    def object_lock_configuration(self):
        """Object Lock settings of the bucket: {'enabled': bool, 'mode': str, 'days': int}."""
        try:
            response = self.request('GET', '', params={'object-lock': ''})
        except S3Error as e:
            if 'ObjectLockConfigurationNotFound' in str(e) or 'HTTP 404' in str(e):
                return {'enabled': False, 'mode': '', 'days': 0}
            raise
        root = ET.fromstring(response.content)

        def find(path):
            return root.findtext(path) or root.findtext(path.replace('{*}', ''))
        days = find('.//{*}DefaultRetention/{*}Days')
        return {
            'enabled': (find('{*}ObjectLockEnabled') or '') == 'Enabled',
            'mode': find('.//{*}DefaultRetention/{*}Mode') or '',
            'days': int(days) if days else 0,
        }

    def get_object(self, key):
        return self.request('GET', key, stream=True)

    def upload_file(self, key, fileobj, size, metadata=None, headers=None):
        """Upload ``fileobj`` (``size`` bytes): one PUT for a small file, a multipart
        upload otherwise (aborted on any error, so nothing half-written stays behind).
        ``headers`` go with the PUT or the start of the multipart upload (e.g. Object Lock).
        Returns the version id given by a versioned bucket, or ''."""
        part_size = part_size_for(size)
        if size <= part_size:
            data = fileobj.read()
            if len(data) != size:
                raise S3Error("Local backup file changed size during the upload.")
            response = self.put_object(key, data, metadata, headers=headers)
            return response.headers.get('x-amz-version-id') or ''
        headers = dict(headers or {})
        headers.update({'x-amz-meta-' + k: v for k, v in (metadata or {}).items()})
        response = self.request('POST', key, params={'uploads': ''}, headers=headers)
        upload_id = ET.fromstring(response.content).findtext('{*}UploadId') or ET.fromstring(
            response.content).findtext('UploadId')
        if not upload_id:
            raise S3Error("The storage did not start the multipart upload.")
        try:
            parts = []
            number = 1
            sent = 0
            while sent < size:
                data = fileobj.read(min(part_size, size - sent))
                if not data:
                    raise S3Error("Local backup file is shorter than expected.")
                md5 = hashlib.md5(data, usedforsecurity=False)
                response = self.request(
                    'PUT', key, params={'partNumber': number, 'uploadId': upload_id},
                    headers={'Content-MD5': base64.b64encode(md5.digest()).decode()}, data=data)
                etag = (response.headers.get('ETag') or '').strip('"')
                if etag and len(etag) == 32 and etag.lower() != md5.hexdigest():
                    raise S3Error("Part %s was stored with a different checksum." % number)
                parts.append((number, response.headers.get('ETag')))
                sent += len(data)
                number += 1
            body = '<CompleteMultipartUpload>%s</CompleteMultipartUpload>' % ''.join(
                '<Part><PartNumber>%d</PartNumber><ETag>%s</ETag></Part>' % (n, e) for n, e in parts)
            response = self.request('POST', key, params={'uploadId': upload_id}, data=body.encode())
            # S3 can answer 200 with an error in the body
            root = ET.fromstring(response.content)
            if root.tag.endswith('Error'):
                raise S3Error("Completing the upload failed: %s" % (root.findtext('Message') or root.findtext('Code')))
            return response.headers.get('x-amz-version-id') or ''
        except BaseException:
            try:
                self.request('DELETE', key, params={'uploadId': upload_id}, expected=(200, 204))
            except Exception as e:
                _logger.warning("Could not abort the multipart upload of %s: %s", key, e)
            raise
