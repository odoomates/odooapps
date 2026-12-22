from werkzeug.exceptions import RequestEntityTooLarge

from odoo.http import request

CHUNK_SIZE = 64 * 1024


def bounded_body(limit):
    """The body of the request as text, RequestEntityTooLarge when it is larger
    than ``limit`` bytes. A route's max_content_length only guards form data on
    this version, and a chunked body has no Content-Length: the body is read
    piece by piece, never more than ``limit`` + 1 bytes."""
    httprequest = request.httprequest
    if httprequest.content_length is not None and httprequest.content_length > limit:
        raise RequestEntityTooLarge()
    # Odoo's request wraps the werkzeug one and does not pass its stream on
    stream = getattr(httprequest, '_HTTPRequest__wrapped', httprequest).stream
    chunks = []
    size = 0
    while size <= limit:
        chunk = stream.read(min(CHUNK_SIZE, limit + 1 - size))
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
    if size > limit:
        raise RequestEntityTooLarge()
    return b''.join(chunks).decode(httprequest.charset or 'utf-8', 'replace')
