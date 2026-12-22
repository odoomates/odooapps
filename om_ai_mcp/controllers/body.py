from werkzeug.exceptions import RequestEntityTooLarge

from odoo.http import request

CHUNK_SIZE = 64 * 1024
MAX_BODY_MB = 10


def max_body():
    """Largest request body of the MCP endpoint (bytes), from the settings."""
    megabytes = request.env['ir.config_parameter'].sudo().get_int('om_ai_mcp.max_body_mb', MAX_BODY_MB)
    return max(1, megabytes) * 1024 * 1024


def bounded_bytes(limit):
    """The body of the request, RequestEntityTooLarge when it is larger than
    ``limit`` bytes. Odoo applies no size limit of a route on this version,
    and a chunked body has no Content-Length: the body is read piece by piece,
    never more than ``limit`` + 1 bytes, and kept for the form parser and
    later reads."""
    httprequest = request.httprequest
    # Odoo's request wraps the werkzeug one and does not pass its stream on
    wrapped = getattr(httprequest, '_HTTPRequest__wrapped', httprequest)
    cached = getattr(wrapped, '_cached_data', None)
    if cached is not None:
        if len(cached) > limit:
            raise RequestEntityTooLarge()
        return cached
    if httprequest.content_length is not None and httprequest.content_length > limit:
        raise RequestEntityTooLarge()
    chunks = []
    size = 0
    while size <= limit:
        chunk = wrapped.stream.read(min(CHUNK_SIZE, limit + 1 - size))
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
    if size > limit:
        raise RequestEntityTooLarge()
    wrapped._cached_data = b''.join(chunks)
    return wrapped._cached_data


def bounded_body(limit):
    """The body of the request as text, at most ``limit`` bytes (see bounded_bytes)."""
    return bounded_bytes(limit).decode(request.httprequest.charset or 'utf-8', 'replace')
