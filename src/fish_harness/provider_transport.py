"""Persistent HTTP transport for LLM providers.

Keeps idle keep-alive sockets per (scheme, host, port) so consecutive calls to
the same provider reuse one TCP/TLS connection.  Explicit proxy configuration
or environment/system proxy settings fall back to urllib's opener (which also
handles HTTP CONNECT tunnelling for HTTPS targets).
"""
from __future__ import annotations

import http.client
import socket
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request


class ProviderHTTPError(Exception):
    """Non-success HTTP response returned by the provider."""

    def __init__(self, status: int, headers, body: str, url: str):
        self.status = int(status)
        self.headers = headers
        self.body = body or ""
        self.url = url
        super().__init__(f"HTTP {self.status}")


class ProviderTransportError(OSError):
    """Network-level transport failure (connection refused, TLS, timeout...)."""


class _PooledResponse:
    def __init__(self, raw, transport: "HttpTransport", key, conn):
        self._raw = raw
        self._transport = transport
        self._key = key
        self._conn = conn
        self._returned = False
        self._closed = False
        self._eof = False

    @property
    def status(self) -> int:
        return int(getattr(self._raw, "status", 0) or 0)

    @property
    def headers(self):
        return self._raw.headers

    def read(self, amt=None):
        data = self._raw.read(amt) if amt is not None else self._raw.read()
        if amt is None:
            self._eof = True
        return data

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        reusable = bool(
            not self._raw.will_close and (self._eof or self._raw.isclosed()))
        try:
            self._raw.close()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            reusable = False
        self._transport._release(self._key, self._conn, reusable)

    def abort(self) -> None:
        """Force-close the underlying socket (used to cancel a streaming call)."""
        try:
            sock = getattr(self._conn, "sock", None)
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    sock.close()
                except OSError:
                    pass
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        try:
            self._raw.close()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        try:
            self._conn.close()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        self._transport._release(self._key, self._conn, False)

    def __iter__(self):
        try:
            for line in self._raw:
                yield line
            self._eof = True
        finally:
            # Generator closed early (e.g. SSE [DONE]) or exhausted.
            self.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


class _UrllibResponse:
    """Thin wrapper over a urllib response used for proxied requests."""

    def __init__(self, raw):
        self._raw = raw

    @property
    def status(self) -> int:
        return int(getattr(self._raw, "status", 200) or 200)

    @property
    def headers(self):
        return self._raw.headers

    def read(self, amt=None):
        return self._raw.read() if amt is None else self._raw.read(amt)

    def close(self) -> None:
        try:
            self._raw.close()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass

    def abort(self) -> None:
        try:
            fp = getattr(self._raw, "fp", None)
            if fp is not None and hasattr(fp, "raw") and hasattr(fp.raw, "close"):
                try:
                    fp.raw.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        try:
            self._raw.close()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass

    def __iter__(self):
        return iter(self._raw)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


def start_cancel_watch(cancel_event, response):
    """Abort ``response`` from a daemon thread as soon as ``cancel_event`` fires.

    The watcher also exits once the response is closed, so normal (non-cancelled)
    requests do not leak one polling thread each.
    """
    if cancel_event is None or response is None:
        return None

    def _closed() -> bool:
        try:
            if getattr(response, "_closed", False) or getattr(response, "closed", False):
                return True
            raw = getattr(response, "_raw", response)
            if getattr(raw, "_closed", False) or getattr(raw, "closed", False):
                return True
            if getattr(raw, "fp", 1) is None:
                return True
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            return True
        return False

    def _watch():
        while True:
            if cancel_event.wait(0.05):
                try:
                    abort = getattr(response, "abort", None)
                    if callable(abort):
                        abort()
                    else:
                        response.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
                return
            if _closed():
                return

    thread = threading.Thread(target=_watch, name="fish-provider-cancel", daemon=True)
    thread.start()
    return thread


class HttpTransport:
    def __init__(self, timeout: float = 120, proxy=None):
        self.timeout = float(timeout or 120)
        self.proxy = self._parse_proxy(proxy)
        self._idle: dict[tuple, list] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _parse_proxy(proxy) -> dict:
        if not proxy:
            return {}
        if isinstance(proxy, str):
            raw = proxy.strip()
            if not raw:
                return {}
            if "://" not in raw:
                raw = "http://" + raw
            return {"http": raw, "https": raw}
        if isinstance(proxy, dict):
            return {str(key).lower(): str(value) for key, value in proxy.items() if value}
        return {}

    def _proxy_for(self, scheme: str, host: str):
        if self.proxy:
            explicit = self.proxy.get(scheme) or self.proxy.get("all")
            if explicit:
                return explicit
        if host in ("127.0.0.1", "localhost", "::1") or host.startswith("127."):
            return None
        try:
            if urllib.request.proxy_bypass(host):
                return None
            proxies = urllib.request.getproxies()
        except (OSError, ValueError, TypeError, RuntimeError, TimeoutError, AttributeError):
            return None
        return proxies.get(scheme) or proxies.get("all")

    def _new_conn(self, scheme: str, host: str, port: int):
        if scheme == "https":
            return http.client.HTTPSConnection(host, port, timeout=self.timeout,
                                               context=ssl.create_default_context())
        return http.client.HTTPConnection(host, port, timeout=self.timeout)

    def _take(self, key, scheme: str, host: str, port: int):
        with self._lock:
            bucket = self._idle.get(key)
            if bucket:
                return bucket.pop(), True
        return self._new_conn(scheme, host, port), False

    def _release(self, key, conn, reusable: bool) -> None:
        if not reusable:
            try:
                conn.close()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            return
        with self._lock:
            bucket = self._idle.setdefault(key, [])
            if len(bucket) >= 2:
                try:
                    conn.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
                return
            bucket.append(conn)

    def close(self) -> None:
        with self._lock:
            bucket = [conn for items in self._idle.values() for conn in items]
            self._idle.clear()
        for conn in bucket:
            try:
                conn.close()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass

    def _open_via_proxy(self, method: str, url: str, body, headers: dict, proxy: str):
        scheme = urllib.parse.urlsplit(url).scheme
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({scheme: proxy}))
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            raw = opener.open(request, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            data = ""
            try:
                data = exc.read().decode("utf-8", "replace")[:4000]
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            raise ProviderHTTPError(exc.code, exc.headers, data, url) from exc
        except urllib.error.URLError as exc:
            raise ProviderTransportError(str(exc.reason)) from exc
        except OSError as exc:
            raise ProviderTransportError(str(exc)) from exc
        return _UrllibResponse(raw)

    def open(self, method: str, url: str, body=None, headers=None):
        parts = urllib.parse.urlsplit(url)
        scheme = (parts.scheme or "").lower()
        host = parts.hostname or ""
        if scheme not in ("http", "https") or not host:
            raise ProviderTransportError(f"unsupported provider URL: {url}")
        port = parts.port or (443 if scheme == "https" else 80)
        request_headers = dict(headers or {})
        proxy = self._proxy_for(scheme, host)
        if proxy:
            request_headers.setdefault("Connection", "close")
            return self._open_via_proxy(method, url, body, request_headers, proxy)
        request_headers.setdefault("Host", parts.netloc)
        request_headers["Connection"] = "keep-alive"
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        key = (scheme, host, port)
        conn, reused = self._take(key, scheme, host, port)
        try:
            conn.request(method, path, body=body, headers=request_headers)
            response = conn.getresponse()
        except (http.client.HTTPException, OSError) as exc:
            try:
                conn.close()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            if reused:
                # Stale keep-alive socket: retry once on a fresh connection.
                conn = self._new_conn(scheme, host, port)
                try:
                    conn.request(method, path, body=body, headers=request_headers)
                    response = conn.getresponse()
                except (http.client.HTTPException, OSError) as exc2:
                    try:
                        conn.close()
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                    raise ProviderTransportError(str(exc2)) from exc2
            else:
                raise ProviderTransportError(str(exc)) from exc
        if response.status >= 400:
            data = ""
            try:
                data = response.read(4000).decode("utf-8", "replace")
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            try:
                conn.close()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            raise ProviderHTTPError(response.status, response.headers, data, url)
        return _PooledResponse(response, self, key, conn)

    def request_bytes(self, method: str, url: str, body=None, headers=None,
                      cancel_event=None) -> bytes:
        response = self.open(method, url, body=body, headers=headers)
        watch = start_cancel_watch(cancel_event, response)
        try:
            return response.read()
        finally:
            response.close()
