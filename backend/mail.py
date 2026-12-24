"""Sending email through Resend (https://resend.com/docs/api-reference/emails/send-email)."""
from __future__ import annotations

import time

import httpx

API = "https://api.resend.com/emails"
TIMEOUT = 15  # seconds
TRIES = 4


class Full(Exception):
    """Resend's daily or monthly limit is used up."""


class Mail:
    def __init__(self, key, sender, *, transport=None, sleep=time.sleep):
        self.sender, self.sleep = sender, sleep
        self.client = httpx.Client(timeout=TIMEOUT, transport=transport, headers={"Authorization": f"Bearer {key}"})

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.client.close()

    def schedule(self, to, message, at, once):
        """Hand Resend an email to send at a later time. Its ID. `once` keeps a retry from making a second email."""
        body = {"from": self.sender, "to": [to], "scheduled_at": at.isoformat(), **message}
        answer = self._post(API, body, {"Idempotency-Key": once})
        answer.raise_for_status()
        return answer.json()["id"]

    def cancel(self, resend_id):
        """Stop an email that's waiting. One that was already sent or canceled is fine too."""
        answer = self._post(f"{API}/{resend_id}/cancel")
        if answer.status_code in (401, 403) or answer.status_code >= 500 or answer.status_code == 429:
            answer.raise_for_status()

    def _post(self, url, body=None, headers=None):
        for left in reversed(range(TRIES)):
            answer = self.client.post(url, json=body, headers=headers)
            if answer.status_code == 429 and "quota" in answer.text:
                raise Full(answer.text[:200])
            if answer.status_code != 429 and answer.status_code < 500 or not left:
                return answer
            self.sleep(2 ** (TRIES - 1 - left))  # 1, 2, then 4 seconds
