"""Safe handling of recording links: HTTPS only, host allowlist, SSRF guard, no credentials/cookies."""
import hashlib
import ipaddress
import socket
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

from app.core.config import settings

MANUAL_UPLOAD_MESSAGE = (
    "Recording cannot be retrieved automatically. Please download the recording from Brototype "
    "Connect using your authorized account and upload the video file here."
)


class UnsafeURL(ValueError):
    pass


def url_hash(url: str) -> str:
    return hashlib.sha256(url.strip().encode()).hexdigest()


def _check_ip(host: str):
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise UnsafeURL(f"Hostname could not be resolved: {host}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            raise UnsafeURL("URL resolves to a non-public address")


def validate_url(url: str, resolve: bool = True) -> str:
    url = (url or "").strip()
    p = urlparse(url)
    if p.scheme != "https":
        raise UnsafeURL("Only https:// links are allowed")
    if p.username or p.password:
        raise UnsafeURL("Credentials in URLs are not allowed")
    host = (p.hostname or "").lower()
    if host not in settings.link_hosts:
        raise UnsafeURL(f"Host not permitted. Allowed: {', '.join(sorted(settings.link_hosts))}")
    if p.port not in (None, 443):
        raise UnsafeURL("Custom ports are not allowed")
    if resolve:
        _check_ip(host)
    return url


@dataclass
class Probe:
    kind: str  # media | page | error
    detail: str = ""
    content_type: str = ""
    final_url: str = ""


def _is_media(ctype: str, url: str) -> bool:
    ctype = ctype.lower().split(";")[0].strip()
    ext = Path(urlparse(url).path).suffix.lstrip(".").lower()
    return ctype.startswith("video/") or (ctype == "application/octet-stream" and ext in settings.extensions)


def _open(client: httpx.Client, url: str):
    """GET with manual redirects; each hop re-validated (SSRF)."""
    for _ in range(4):
        validate_url(url)
        req = client.build_request("GET", url, headers={"Range": "bytes=0-0"})
        resp = client.send(req, stream=True, follow_redirects=False)
        if resp.is_redirect:
            nxt = urljoin(url, resp.headers.get("location", ""))
            resp.close()
            url = nxt
            continue
        return resp, url
    raise UnsafeURL("Too many redirects")


def probe(url: str, transport: httpx.BaseTransport | None = None) -> Probe:
    try:
        with httpx.Client(timeout=15, transport=transport, trust_env=False) as client:
            resp, final = _open(client, url)
            try:
                ctype = resp.headers.get("content-type", "")
                if resp.status_code in (401, 403):
                    return Probe("page", "Access requires authentication", ctype, final)
                if resp.status_code >= 400:
                    return Probe("error", f"Server returned HTTP {resp.status_code}", ctype, final)
                if _is_media(ctype, final):
                    return Probe("media", "", ctype, final)
                return Probe("page", "Link returns a playback page, not a media file", ctype, final)
            finally:
                resp.close()
    except UnsafeURL as e:
        return Probe("error", str(e))
    except httpx.HTTPError as e:
        return Probe("error", f"Network error: {type(e).__name__}")


def download(url: str, dest: Path, max_bytes: int, transport: httpx.BaseTransport | None = None) -> tuple[int, str]:
    """Download an (already probed) media URL to dest. Returns (size, sha256)."""
    h = hashlib.sha256()
    size = 0
    with httpx.Client(timeout=settings.link_download_timeout, transport=transport, trust_env=False) as client:
        current = url
        for _ in range(4):
            validate_url(current)
            req = client.build_request("GET", current)
            resp = client.send(req, stream=True, follow_redirects=False)
            if resp.is_redirect:
                current = urljoin(current, resp.headers.get("location", ""))
                resp.close()
                continue
            break
        else:
            raise UnsafeURL("Too many redirects")
        try:
            resp.raise_for_status()
            if not _is_media(resp.headers.get("content-type", ""), current):
                raise UnsafeURL("Link did not return a media file")
            with open(dest, "wb") as f:
                for chunk in resp.iter_bytes(1024 * 1024):
                    size += len(chunk)
                    if size > max_bytes:
                        raise UnsafeURL("File exceeds the maximum allowed size")
                    h.update(chunk)
                    f.write(chunk)
        finally:
            resp.close()
    return size, h.hexdigest()
