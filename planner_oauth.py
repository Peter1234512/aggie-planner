"""Authorize Streamlit Agent API requests using Auth0 access tokens."""

from dataclasses import dataclass
from hashlib import sha256
import os
import re
import ssl
from urllib.parse import urlsplit

import certifi
import jwt
import streamlit as st
from jwt.exceptions import (
    InvalidKeyError,
    InvalidTokenError,
    PyJWKClientConnectionError,
    PyJWKClientError,
    PyJWKSetError,
)
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from streamlit.errors import StreamlitSecretNotFoundError

AGENT_PATH = "/_stcore/agent/"
MCP_PATH = AGENT_PATH + "mcp"
WELL_KNOWN = "/.well-known/oauth-protected-resource"
PRINCIPAL_HEADER = b"x-planner-oauth-subject"
READ_SCOPE = "planner:read"


def setting(name):
    if name in os.environ:
        return os.environ[name]
    try:
        return st.secrets.get(name, "")
    except StreamlitSecretNotFoundError:
        return ""


@dataclass(frozen=True)
class OAuthSettings:
    issuer: str
    resource: str

    def __post_init__(self):
        issuer = urlsplit(self.issuer)
        resource = urlsplit(self.resource)
        if (issuer.scheme != "https" or not issuer.hostname
                or self.issuer != f"https://{issuer.hostname}/"):
            raise ValueError("MCP_OAUTH_ISSUER must be the HTTPS Auth0 tenant origin with a trailing slash.")
        if (resource.scheme != "https" or not resource.hostname
                or resource.path not in (MCP_PATH, "/~/+" + MCP_PATH)
                or self.resource != f"https://{resource.hostname}{resource.path}"):
            raise ValueError("MCP_OAUTH_RESOURCE must be the exact public HTTPS MCP URL.")

    @classmethod
    def load(cls):
        issuer = setting("MCP_OAUTH_ISSUER")
        resource = setting("MCP_OAUTH_RESOURCE")
        # The fictional demo can also be run without OAuth.
        return cls(issuer, resource) if issuer or resource else None

    @property
    def metadata_url(self):
        return self.resource.removesuffix(MCP_PATH) + WELL_KNOWN


class OAuthGate:
    def __init__(self, app, settings):
        self.app = app
        self.settings = settings
        if settings is not None:
            self.jwks = jwt.PyJWKClient(
                settings.issuer + ".well-known/jwks.json", timeout=4, lifespan=300,
                cooldown_duration=30, ssl_context=ssl.create_default_context(cafile=certifi.where()),
            )

    def _claims(self, token):
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str) or not header["kid"]:
            raise InvalidTokenError("Expected RS256 and a signing key ID.")
        key = self.jwks.get_signing_key(header["kid"])
        return jwt.decode(
            token, key.key, algorithms=["RS256"], issuer=self.settings.issuer,
            audience=self.settings.resource, options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )

    def _challenge(self, error=None, status=401):
        header = f'Bearer resource_metadata="{self.settings.metadata_url}", scope="{READ_SCOPE}"'
        if error:
            header += f', error="{error}"'
        return JSONResponse(
            {"error": error or "authorization_required"}, status_code=status,
            headers={"WWW-Authenticate": header, "Cache-Control": "no-store"},
        )

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = [(name, value) for name, value in scope["headers"]
                   if name.lower() != PRINCIPAL_HEADER]
        scope = {**scope, "headers": headers}
        path = scope["path"].removeprefix("/~/+")
        if self.settings is None or scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if (path in (WELL_KNOWN, WELL_KNOWN + MCP_PATH)
                and scope["method"] in ("GET", "HEAD")):
            response = JSONResponse({
                "resource": self.settings.resource,
                "authorization_servers": [self.settings.issuer],
                "scopes_supported": [READ_SCOPE],
                "bearer_methods_supported": ["header"],
                "resource_name": "Aggie Course Planner",
            })
            await response(scope, receive, send)
            return
        if not path.startswith(AGENT_PATH) or path == AGENT_PATH + "openapi.json":
            await self.app(scope, receive, send)
            return

        credentials = [value for name, value in headers if name.lower() == b"authorization"]
        if not credentials:
            await self._challenge()(scope, receive, send)
            return
        match = (re.fullmatch(rb"(?i:Bearer) ([A-Za-z0-9_.-]+)", credentials[0])
                 if len(credentials) == 1 and len(credentials[0]) <= 8192 else None)
        if not match:
            await self._challenge("invalid_token")(scope, receive, send)
            return
        try:
            claims = await run_in_threadpool(self._claims, match[1].decode("ascii"))
        except (PyJWKClientConnectionError, PyJWKSetError, InvalidKeyError):
            response = JSONResponse({"error": "authorization_unavailable"}, status_code=503)
            await response(scope, receive, send)
            return
        except (InvalidTokenError, PyJWKClientError):
            await self._challenge("invalid_token")(scope, receive, send)
            return
        scopes = claims.get("scope", "")
        subject = claims["sub"]
        if not subject or claims.get("gty") == "client-credentials":
            await self._challenge("invalid_token")(scope, receive, send)
            return
        if not isinstance(scopes, str) or READ_SCOPE not in scopes.split():
            await self._challenge("insufficient_scope", 403)(scope, receive, send)
            return

        # Bind Streamlit agent sessions to the verified principal.
        principal = sha256(f"{self.settings.issuer}\n{subject}".encode()).hexdigest().encode("ascii")
        scope["headers"] = [(name, value) for name, value in headers if name.lower() != b"authorization"]
        scope["headers"].append((PRINCIPAL_HEADER, principal))
        await self.app(scope, receive, send)
