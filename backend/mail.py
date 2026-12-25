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

    def send(self, to, message, once):
        """Send an email now. Resend's ID for it. `once` keeps a retry from sending a second one."""
        answer = self._post({"from": self.sender, "to": [to], **message}, {"Idempotency-Key": once})
        answer.raise_for_status()
        return answer.json()["id"]

    def _post(self, body, headers):
        for left in reversed(range(TRIES)):
            answer = self.client.post(API, json=body, headers=headers)
            if answer.status_code == 429 and "quota" in answer.text:
                raise Full(answer.text[:200])
            if answer.status_code != 429 and answer.status_code < 500 or not left:
                return answer
            self.sleep(2 ** (TRIES - 1 - left))  # 1, 2, then 4 seconds
