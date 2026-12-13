"""A tiny proxy on 127.0.0.1 so that DYNAMIC does the connecting when yt-dlp.exe can't.

yt-dlp.exe has its own network stack: its own DNS lookup and its own program identity for the firewall / antivirus. On some PCs that
fails ("Could not resolve host", "Unable to download ... HTTPSConnection") while Python - and so Dynamic - connects fine.

It is started only after such a failure, for the retry: yt-dlp is told  --proxy http://dynamic:<token>@127.0.0.1:<port>  and asks this
helper to open the connection (CONNECT for https, or a plain http:// request). The helper opens it with the operating system's own
resolver, IPv4 first. The TLS conversation stays between yt-dlp and the site - nothing is read or changed here. Only this PC can reach
the helper (127.0.0.1) and only with the random token of this run.
"""
import base64
import secrets
import select
import socket
import threading
from urllib.parse import urlsplit

_state = {"server": None, "port": 0, "token": ""}
_lock = threading.Lock()


def url():
    """http://dynamic:<token>@127.0.0.1:<port> - starts the helper on first use (raises OSError if it can't)."""
    with _lock:
        if _state["server"] is None:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                srv.bind(("127.0.0.1", 0))
                srv.listen(32)
            except OSError:
                srv.close()
                raise
            _state.update(server=srv, port=srv.getsockname()[1], token=secrets.token_urlsafe(12))
            threading.Thread(target=_serve, args=(srv, _state["token"]), daemon=True).start()
        return "http://dynamic:%s@127.0.0.1:%d" % (_state["token"], _state["port"])


def _serve(srv, token):
    while True:
        try:
            conn, _addr = srv.accept()
        except OSError:
            return
        threading.Thread(target=_handle, args=(conn, token), daemon=True).start()


def _authorized(value, token):
    try:
        kind, _, blob = value.partition(" ")
        if kind.lower() != "basic":
            return False
        user, _, password = base64.b64decode(blob.strip()).decode("latin-1").partition(":")
        return secrets.compare_digest(password, token)
    except Exception:
        return False


def _connect(host, port):
    """A connection to host:port through the operating system's resolver - IPv4 addresses first (a broken IPv6 route is a common cause)."""
    last, infos = None, []
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            infos += socket.getaddrinfo(host, port, family, socket.SOCK_STREAM)
        except OSError as e:
            last = last or e
    for family, kind, proto, _canon, addr in infos:
        s = socket.socket(family, kind, proto)
        s.settimeout(12)
        try:
            s.connect(addr)
            s.settimeout(None)
            return s
        except OSError as e:
            last = e
            s.close()
    raise last or OSError("no address for %s" % host)


def _relay(a, b):
    socks = [a, b]
    while True:
        readable, _w, broken = select.select(socks, [], socks, 120)
        if broken or not readable:
            return
        for s in readable:
            data = s.recv(65536)
            if not data:
                return
            (b if s is a else a).sendall(data)


def _reply(client, line):
    try:
        client.sendall(line.encode("latin-1") + b"\r\nContent-Length: 0\r\n\r\n")
    except OSError:
        pass


def _handle(client, token):
    upstream = None
    try:
        client.settimeout(30)
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = client.recv(8192)
            if not chunk or len(head) > 65536:
                return
            head += chunk
        header, _sep, rest = head.partition(b"\r\n\r\n")
        lines = header.decode("latin-1").split("\r\n")
        method, target, version = (lines[0].split(" ", 2) + ["", ""])[:3]
        auth = ""
        for line in lines[1:]:
            name, _, value = line.partition(":")
            if name.strip().lower() == "proxy-authorization":
                auth = value.strip()
        if not _authorized(auth, token):
            _reply(client, 'HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Basic realm="Dynamic"')
            return
        if method.upper() == "CONNECT":
            host, _, port = target.rpartition(":")
            try:
                upstream = _connect(host.strip("[]"), int(port or 443))
            except (OSError, ValueError):
                _reply(client, "HTTP/1.1 502 Bad Gateway")
                return
            client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            if rest:
                upstream.sendall(rest)
        else:                                            # a plain http://host/path request
            parts = urlsplit(target)
            if not parts.hostname:
                _reply(client, "HTTP/1.1 400 Bad Request")
                return
            try:
                upstream = _connect(parts.hostname, parts.port or 80)
            except OSError:
                _reply(client, "HTTP/1.1 502 Bad Gateway")
                return
            out = ["%s %s %s" % (method, (parts.path or "/") + (("?" + parts.query) if parts.query else ""), version or "HTTP/1.1")]
            out += [l for l in lines[1:] if l.split(":", 1)[0].strip().lower() not in ("proxy-authorization", "proxy-connection", "connection")]
            out.append("Connection: close")
            upstream.sendall(("\r\n".join(out) + "\r\n\r\n").encode("latin-1") + rest)
        client.settimeout(None)
        _relay(client, upstream)
    except (OSError, ValueError):
        pass
    finally:
        for s in (client, upstream):
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass
