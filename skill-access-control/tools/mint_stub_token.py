#!/usr/bin/env python3
"""Mint an HS256 *stub* access token for local P1 testing.

Stands in for agent-idp until P2. NOT for production — production tokens come
from agent-idp (asymmetric, after CIBA approval).

Usage:
  TOKEN_HS256_SECRET=... python3 mint_stub_token.py \
      --sub system:serviceaccount:agent-requester:requester \
      --scope skill:pci-k8s-runbooks:read \
      [--aud skill-gateway] [--iss stub-issuer] [--ttl 600]
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import time


def b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sub", required=True)
    ap.add_argument("--scope", required=True)
    ap.add_argument("--aud", default="skill-gateway")
    ap.add_argument("--iss", default="stub-issuer")
    ap.add_argument("--ttl", type=int, default=600)
    args = ap.parse_args()

    secret = os.environ.get("TOKEN_HS256_SECRET", "").encode()
    if not secret:
        raise SystemExit("set TOKEN_HS256_SECRET")

    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    claims = {
        "iss": args.iss, "sub": args.sub, "aud": args.aud,
        "scope": args.scope, "iat": now, "nbf": now, "exp": now + args.ttl,
        "jti": b64url(os.urandom(9)),
    }
    signing_input = f"{b64url(json.dumps(header).encode())}.{b64url(json.dumps(claims).encode())}"
    sig = hmac.new(secret, signing_input.encode(), hashlib.sha256).digest()
    print(f"{signing_input}.{b64url(sig)}")


if __name__ == "__main__":
    main()
