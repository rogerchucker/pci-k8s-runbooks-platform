#!/usr/bin/env python3
"""Agent-side skill fetcher (P1 client).

Fetches a signed skill bundle from the Skill Gateway with a Bearer token,
verifies the signature and every per-file sha256, and installs the files into a
target skills directory. This is what a requesting agent runs *after* it has
been granted access (P5 wires it into the agent runtime + /reload-plugins).

Usage:
  BUNDLE_HMAC_SECRET=... python3 fetch_skill.py \
      --url http://127.0.0.1:8080 --skill pci-k8s-runbooks \
      --token "$TOKEN" --out ./installed-skills
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import urllib.request


def verify_signature(bundle: dict, secret: bytes) -> bool:
    canon = f"{bundle['skill']}\n{bundle['version']}\n{bundle['issued_at']}\n" + "\n".join(
        f"{f['path']}:{f['sha256']}" for f in bundle["files"]
    )
    expected = hmac.new(secret, canon.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, bundle.get("signature", ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="gateway base URL")
    ap.add_argument("--skill", required=True)
    ap.add_argument("--token", required=True)
    ap.add_argument("--out", default="./installed-skills")
    ap.add_argument("--dpop", default=None, help="optional DPoP proof header value")
    args = ap.parse_args()

    secret = os.environ.get("BUNDLE_HMAC_SECRET", "").encode()
    if not secret:
        raise SystemExit("set BUNDLE_HMAC_SECRET (P1 stub verification key)")

    req = urllib.request.Request(f"{args.url}/skills/{args.skill}/bundle")
    req.add_header("Authorization", f"Bearer {args.token}")
    if args.dpop:
        req.add_header("DPoP", args.dpop)
    with urllib.request.urlopen(req, timeout=10) as r:
        bundle = json.loads(r.read())

    if not verify_signature(bundle, secret):
        raise SystemExit("FAIL: bundle signature invalid — refusing to install")

    dest_root = os.path.join(args.out, bundle["skill"])
    installed = 0
    for f in bundle["files"]:
        content = base64.b64decode(f["content_b64"])
        if hashlib.sha256(content).hexdigest() != f["sha256"]:
            raise SystemExit(f"FAIL: sha256 mismatch for {f['path']} — refusing to install")
        # path-traversal guard on the agent side too
        target = os.path.normpath(os.path.join(dest_root, f["path"]))
        if not target.startswith(os.path.normpath(dest_root) + os.sep):
            raise SystemExit(f"FAIL: unsafe path {f['path']}")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as fh:
            fh.write(content)
        installed += 1

    print(f"OK: verified + installed {installed} files of "
          f"'{bundle['skill']}' v{bundle['version']} -> {dest_root}")


if __name__ == "__main__":
    main()
