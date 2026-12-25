"""Public https origin of an incoming request (behind the ingress), for links in emails."""

import os

from fastapi import Request


def public_origin(request: Request) -> str | None:
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme).split(",")[0].strip()
    if not host or host.startswith(("localhost", "127.0.0.1", "0.0.0.0")) or proto != "https":
        return (os.environ.get("APP_URL") or "").rstrip("/") or None  # local call: configured URL
    return f"https://{host}"
