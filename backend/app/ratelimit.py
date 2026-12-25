"""Limits how many predictions one client can ask for. Counters live in memory and start again with the server."""

from __future__ import annotations

import ipaddress
import math
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from threading import Lock
from typing import Any

WINDOW_SECONDS = 60
MAX_CLIENTS = 5000  # per limiter


class RateLimiter:
    """At most ``limit`` accepted requests per client in any ``WINDOW_SECONDS``. Refused requests are not counted."""

    def __init__(self, limit: int, max_clients: int = MAX_CLIENTS, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit, self.max_clients, self.clock = limit, max_clients, clock
        self._lock = Lock()
        # Ordered by latest accepted request, so the clients to forget are always at the front.
        self._accepted: OrderedDict[str, deque[float]] = OrderedDict()

    @property
    def clients(self) -> int:
        """How many clients are remembered."""
        return len(self._accepted)

    def wait(self, client: str) -> int:
        """Count the request and return 0, or return the whole seconds until the client may try again."""
        with self._lock:  # checking and counting are one step, so simultaneous requests cannot pass together
            now = self.clock()
            expired = now - WINDOW_SECONDS
            while self._accepted and next(iter(self._accepted.values()))[-1] <= expired:
                self._accepted.popitem(last=False)
            times = self._accepted.get(client)
            if times is None:
                if len(self._accepted) >= self.max_clients:
                    self._accepted.popitem(last=False)
                times = self._accepted[client] = deque()
            while times and times[0] <= expired:
                times.popleft()
            if len(times) >= self.limit:
                return max(1, math.ceil(times[0] + WINDOW_SECONDS - now))
            times.append(now)
            self._accepted.move_to_end(client)
            return 0


def parse_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Read ``1.2.3.4``, ``1.2.3.4:567``, ``2001:db8::1`` or ``[2001:db8::1]:567``. Anything else gives None."""
    value = value.strip()
    if value.startswith("["):
        value, closed, port = value[1:].partition("]")
        if not closed or port and not (port.startswith(":") and port[1:].isdigit()):
            return None
    elif value.count(":") == 1:
        value, port = value.split(":")
        if not port.isdigit():
            return None
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def client_key(scope: Any, trusted_proxies: int) -> str:
    """The address a request is counted under.

    Each proxy adds the address it was contacted from to the right end of X-Forwarded-For. With N trusted proxies,
    only the last N entries were written by them, and the Nth from the right is who contacted the outermost one:

        trusted_proxies=2, "fake, 203.0.113.9, 10.0.0.1"  ->  203.0.113.9

    Entries further left can be made up by the client and are never used. If the header is missing, has fewer than N
    entries, or any of the last N is not an IP address, the connection address is used. With N=0 the header is ignored.
    This is only as good as N: too high lets clients fake addresses, too low makes them share a limit.
    """
    ip = None
    if trusted_proxies:
        lines = [value.decode("latin-1") for name, value in scope["headers"] if name == b"x-forwarded-for"]
        entries = ",".join(lines).split(",")[-trusted_proxies:]
        found = [parse_ip(e) for e in entries]
        if len(found) == trusted_proxies and None not in found:
            ip = found[0]
    if ip is None:
        connection = (scope.get("client") or ("unknown",))[0]
        ip = parse_ip(connection)
        if ip is None:
            return connection
    if ip.version == 6:  # one customer usually has a whole /64, so its addresses count as one
        return str(ipaddress.ip_network((int(ip), 64), strict=False))
    return str(ip)


class RateLimit:
    """Refuses POST requests over the limit before their body is read. OPTIONS and other methods are not counted."""

    def __init__(self, app: Any, limiters: dict[str, RateLimiter], trusted_proxies: int, error: Any) -> None:
        self.app, self.limiters, self.trusted_proxies, self.error = app, limiters, trusted_proxies, error

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        limiter = self.limiters.get(scope["path"]) if scope["type"] == "http" and scope["method"] == "POST" else None
        if limiter is not None:
            if seconds := limiter.wait(client_key(scope, self.trusted_proxies)):
                unit = "second" if seconds == 1 else "seconds"
                refuse = self.error(429, "rate_limited", f"Too many requests. Try again in {seconds} {unit}.",
                                    {"Retry-After": str(seconds)})
                return await refuse(scope, receive, send)
        await self.app(scope, receive, send)
