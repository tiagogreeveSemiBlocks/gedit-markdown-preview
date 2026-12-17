"""Inline local images into rendered HTML as data: URIs.

WebKit only lets a page load file:// subresources when the page itself is a
file:// URL and file access is enabled — and even then the policy has proven
unreliable across versions. Inlining referenced images as base64 data URIs
sidesteps WebKit's loader entirely. Only runs when ``allow_file_access`` is
enabled; remote and already-inline sources are left untouched.
"""

import base64
import re
import sys
from urllib.parse import unquote, urlparse
from urllib.request import pathname2url

MIME_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".ico": "image/x-icon",
    ".avif": "image/avif",
}

MAX_IMAGE_BYTES = 20 * 1024 * 1024

IMG_SRC_RE = re.compile(r"<img\b[^>]*?\bsrc=\"([^\"]+)\"", re.IGNORECASE)


def _is_remote(src):
    if src.startswith("//"):
        return True
    parsed = urlparse(src)
    return parsed.scheme not in ("", "file")


def data_uri(path):
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) > MAX_IMAGE_BYTES:
        return None
    mime = MIME_TYPES.get(path.suffix.lower(), "application/octet-stream")
    return "data:%s;base64,%s" % (mime, base64.b64encode(data).decode("ascii"))


def _resolve(src, base_dir):
    if src.startswith("file://"):
        src = unquote(urlparse(src).path)
    else:
        src = unquote(src)
    if src.startswith("/"):
        return None
    try:
        candidate = (base_dir / src).resolve()
    except Exception:
        return None
    return candidate


def inline_images(html, base_dir, allow_file_access=True):
    """Replace relative <img src> targets with data: URIs where possible."""
    if not allow_file_access or base_dir is None:
        return html
    inlined = []

    def replace(match):
        src = match.group(1)
        if _is_remote(src) or src.startswith("data:"):
            return match.group(0)
        candidate = _resolve(src, base_dir)
        if candidate is None or not candidate.is_file():
            _log("image not found, left as-is: %s (looked next to %s)"
                 % (src, base_dir))
            return match.group(0)
        uri = data_uri(candidate)
        if uri is None:
            _log("image could not be read: %s" % candidate)
            return match.group(0)
        inlined.append(src)
        return match.group(0).replace(
            'src="%s"' % src, 'src="%s"' % uri, 1)

    result = IMG_SRC_RE.sub(replace, html)
    if inlined:
        _log("inlined %d image(s): %s" % (len(inlined), ", ".join(inlined)))
    return result


def file_uri(path):
    return "file://" + pathname2url(str(path))


def _log(message):
    sys.stderr.write("markdown-preview: %s\n" % message)
