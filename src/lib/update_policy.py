# -*- coding: utf-8 -*-
"""Fetch and evaluate Twist Pro's public mandatory-update policy."""
import re
import time

import requests

UPDATE_POLICY_URL = (
    "https://raw.githubusercontent.com/wwwyoussefyasser4-lab/Twist-pro/"
    "uploaded-source-2.1.0/update-policy.json"
)


def version_tuple(value):
    """Parse a numeric dotted version, optionally accepting a v prefix."""
    text = str(value or "").strip().lower()
    if text.startswith("v"):
        text = text[1:]
    if not re.fullmatch(r"\d+(?:\.\d+){0,3}", text):
        raise ValueError("invalid semantic version")
    parts = [int(part) for part in text.split(".")]
    return tuple(parts + [0] * (4 - len(parts)))


def requires_update(current_version, policy):
    minimum = policy.get("min_supported_version")
    if not minimum:
        return False
    return version_tuple(current_version) < version_tuple(minimum)


def fetch_update_policy(url=UPDATE_POLICY_URL, timeout=(2.5, 4.0)):
    response = requests.get(
        url,
        params={"_": int(time.time())},
        headers={"Cache-Control": "no-cache", "Pragma": "no-cache"},
        timeout=timeout,
        allow_redirects=True,
    )
    response.raise_for_status()
    policy = response.json()
    if not isinstance(policy, dict):
        raise ValueError("update policy must be a JSON object")
    version_tuple(policy.get("min_supported_version", "0"))
    version_tuple(policy.get("latest_version", policy.get("min_supported_version", "0")))
    return policy
