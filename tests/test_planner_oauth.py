import json
import time
import unittest
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.testclient import TestClient

from planner_oauth import MCP_PATH, OAuthGate, OAuthSettings, READ_SCOPE, WELL_KNOWN


async def dashboard(scope, receive, send):
    request = Request(scope, receive)
    await JSONResponse({
        "subject": request.headers.get("x-planner-oauth-subject"),
        "authorization": request.headers.get("authorization"),
    })(scope, receive, send)


class PlannerOAuthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = OAuthSettings(
            issuer="https://planner-test.auth0.example/",
            resource="https://planner-test.streamlit.app/~/+" + MCP_PATH,
        )
        cls.key = generate_private_key(public_exponent=65537, key_size=2048)
        cls.other_key = generate_private_key(public_exponent=65537, key_size=2048)
        cls.jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.key.public_key()))
        cls.jwk.update(kid="test", use="sig", alg="RS256")

    def setUp(self):
        self.gate = OAuthGate(dashboard, self.settings)
        self.client = TestClient(self.gate)
        mocked_keys = patch.object(self.gate.jwks, "fetch_data", return_value={"keys": [self.jwk]})
        mocked_keys.start()
        self.addCleanup(mocked_keys.stop)

    def token(self, signer=None, **changes):
        now = int(time.time())
        claims = {
            "iss": self.settings.issuer, "aud": self.settings.resource,
            "sub": "auth0|sample", "exp": now + 60, "iat": now, "scope": READ_SCOPE,
            **changes,
        }
        value = jwt.encode(claims, signer or self.key, algorithm="RS256", headers={"kid": "test"})
        return {"Authorization": f"Bearer {value}"}

    def test_discovery_and_alternate_agent_api(self):
        for path in (MCP_PATH, "/_stcore/agent/interact", "/~/+" + MCP_PATH):
            with self.subTest(path=path):
                request = self.client.post(path)
                self.assertEqual(request.status_code, 401)
                self.assertIn(self.settings.metadata_url, request.headers["www-authenticate"])
        metadata = self.client.get("/~/+" + WELL_KNOWN).json()
        self.assertEqual(metadata["resource"], self.settings.resource)
        self.assertEqual(metadata["authorization_servers"], [self.settings.issuer])
        self.assertEqual(metadata["scopes_supported"], [READ_SCOPE])

    def test_valid_sign_in_and_spoofed_headers(self):
        headers = {**self.token(), "X-Planner-OAuth-Subject": "unverified"}
        first = self.client.post(MCP_PATH, headers=headers)
        second = self.client.post(MCP_PATH, headers=self.token(sub="auth0|another"))
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertNotEqual(first.json()["subject"], "unverified")
        self.assertNotEqual(first.json()["subject"], second.json()["subject"])
        self.assertIsNone(first.json()["authorization"])
        self.assertIsNone(self.client.get("/", headers=headers).json()["subject"])

    def test_invalid_tokens_and_missing_permission(self):
        for headers in (
            self.token(aud="https://different.example/mcp"),
            self.token(iss="https://different.example/"),
            self.token(exp=int(time.time()) - 60),
            self.token(signer=self.other_key),
            self.token(gty="client-credentials"),
        ):
            self.assertEqual(self.client.post(MCP_PATH, headers=headers).status_code, 401)
        no_scope = self.client.post(MCP_PATH, headers=self.token(scope="openid"))
        self.assertEqual(no_scope.status_code, 403)
