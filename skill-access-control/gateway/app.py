#!/usr/bin/env python3
"""
Skill Gateway (Policy Enforcement Point) — P1 reference implementation.

Serves access-controlled skill bundles to in-cluster agents. It is a *pure
enforcement point*: it does not approve anything. It validates the access token
issued by the Authorization Server (agent-idp) and, if the token carries the
right scope for the requested skill, returns a signed, integrity-checked bundle
of the skill's files (SKILL.md + reference/).

Scope of P1 (see ../DESIGN.md §15):
  - JWT validation: iss, aud, exp, and per-skill scope.
  - Skill-bundle + manifest API with per-file sha256 + a signature over the
    manifest, so the agent can verify integrity before installing.
  - Stdlib only -> runs from a stock python image via ConfigMap (no registry).

Deliberately deferred (clearly marked TODO):
  - P2: replace HS256 stub verification with agent-idp JWKS / ES256 + OPA tiers.
  - P4: DPoP sender-constraint (asymmetric proof) + asymmetric bundle signing
        with the IdP key + grant introspection/revocation.

Config via env:
  SKILLS_DIR            (default /skills)         root holding <skill-id>/...
  REGISTRY_FILE         (default /config/registry.json)
  GATEWAY_AUDIENCE      (default skill-gateway)   required `aud` claim
  EXPECTED_ISSUER       (default stub-issuer)     required `iss` claim
  TOKEN_HS256_SECRET    (required)                stub HS256 verification key
  BUNDLE_HMAC_SECRET    (required)                stub bundle-signing key
  REQUIRE_DPOP          (default "false")         P4 hook; if true, require header
  PORT                  (default 8080)
"""
import base64
import hashlib
import hmac
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SKILLS_DIR = os.environ.get("SKILLS_DIR", "/skills")
REGISTRY_FILE = os.environ.get("REGISTRY_FILE", "/config/registry.json")
GATEWAY_AUDIENCE = os.environ.get("GATEWAY_AUDIENCE", "skill-gateway")
EXPECTED_ISSUER = os.environ.get("EXPECTED_ISSUER", "stub-issuer")
TOKEN_SECRET = os.environ.get("TOKEN_HS256_SECRET", "").encode()
BUNDLE_SECRET = os.environ.get("BUNDLE_HMAC_SECRET", "").encode()
REQUIRE_DPOP = os.environ.get("REQUIRE_DPOP", "false").lower() == "true"
PORT = int(os.environ.get("PORT", "8080"))

SKILL_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


# ---------------------------------------------------------------- token / jwt
def b64url_decode(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


class AuthError(Exception):
    def __init__(self, status, msg):
        self.status, self.msg = status, msg


def verify_token(authz_header: str) -> dict:
    """Validate the HS256 stub access token. Returns claims or raises AuthError.

    P2 TODO: fetch agent-idp JWKS and verify ES256/RS256 instead of HS256, and
    consult OPA/grant store rather than trusting scope alone.
    """
    if not authz_header or not authz_header.startswith("Bearer "):
        raise AuthError(401, "missing bearer token")
    token = authz_header[len("Bearer "):].strip()
    parts = token.split(".")
    if len(parts) != 3:
        raise AuthError(401, "malformed token")
    signing_input = f"{parts[0]}.{parts[1]}".encode()
    try:
        header = json.loads(b64url_decode(parts[0]))
        claims = json.loads(b64url_decode(parts[1]))
        sig = b64url_decode(parts[2])
    except Exception:
        raise AuthError(401, "undecodable token")
    if header.get("alg") != "HS256":
        raise AuthError(401, "unsupported alg (P1 stub expects HS256)")
    if not TOKEN_SECRET:
        raise AuthError(500, "gateway misconfigured: no token secret")
    expected = hmac.new(TOKEN_SECRET, signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(expected, sig):
        raise AuthError(401, "bad signature")
    now = int(time.time())
    if claims.get("iss") != EXPECTED_ISSUER:
        raise AuthError(401, "wrong issuer")
    aud = claims.get("aud")
    aud_ok = aud == GATEWAY_AUDIENCE or (isinstance(aud, list) and GATEWAY_AUDIENCE in aud)
    if not aud_ok:
        raise AuthError(401, "wrong audience")
    if int(claims.get("exp", 0)) <= now:
        raise AuthError(401, "token expired")
    if int(claims.get("nbf", 0)) > now:
        raise AuthError(401, "token not yet valid")
    return claims


def require_scope(claims: dict, scope: str):
    scopes = str(claims.get("scope", "")).split()
    if scope not in scopes:
        raise AuthError(403, f"insufficient scope; need '{scope}'")


def check_dpop(headers):
    # P4 TODO: verify the DPoP proof JWT signature, htm/htu/iat, and that its
    # public-key thumbprint matches the token's cnf.jkt. P1 only enforces presence.
    if REQUIRE_DPOP and not headers.get("DPoP"):
        raise AuthError(401, "DPoP proof required")


# ---------------------------------------------------------------- skills/io
def load_registry() -> dict:
    try:
        with open(REGISTRY_FILE) as f:
            return json.load(f).get("skills", {})
    except FileNotFoundError:
        return {}


def skill_dir(skill_id: str) -> str:
    if not SKILL_ID_RE.match(skill_id):
        raise AuthError(400, "invalid skill id")
    d = os.path.realpath(os.path.join(SKILLS_DIR, skill_id))
    # path-traversal guard: resolved dir must stay under SKILLS_DIR
    if not d.startswith(os.path.realpath(SKILLS_DIR) + os.sep):
        raise AuthError(400, "invalid skill id")
    if not os.path.isdir(d):
        raise AuthError(404, "skill not found")
    return d


def collect_files(base: str):
    """Yield (relpath, bytes) for every regular file under base, sorted."""
    out = []
    for root, _dirs, files in os.walk(base):
        for name in files:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, base)
            # skip k8s configmap symlink internals (..data, ..2024_..)
            if any(p.startswith("..") for p in rel.split(os.sep)):
                continue
            with open(full, "rb") as fh:
                out.append((rel.replace(os.sep, "/"), fh.read()))
    out.sort(key=lambda x: x[0])
    return out


def build_manifest(skill_id: str, version: str, files) -> dict:
    return {
        "skill": skill_id,
        "version": version,
        "files": [{"path": p, "sha256": hashlib.sha256(b).hexdigest()} for p, b in files],
    }


def sign_manifest(manifest: dict, issued_at: int) -> str:
    """Stub HMAC signature over the canonical manifest.

    P4 TODO: replace with an asymmetric signature using the agent-idp signing
    key so agents verify against a published public key, not a shared secret.
    """
    canon = f"{manifest['skill']}\n{manifest['version']}\n{issued_at}\n" + "\n".join(
        f"{f['path']}:{f['sha256']}" for f in manifest["files"]
    )
    return hmac.new(BUNDLE_SECRET, canon.encode(), hashlib.sha256).hexdigest()


# ---------------------------------------------------------------- http
class Handler(BaseHTTPRequestHandler):
    server_version = "skill-gateway/0.1"

    def _send(self, status, obj, ctype="application/json"):
        body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, fmt, *args):
        # structured-ish access log to stdout (shipped to SIEM in prod, RB7)
        print(json.dumps({"ts": int(time.time()), "client": self.client_address[0],
                           "req": self.requestline}), flush=True)

    def do_GET(self):
        try:
            self.route()
        except AuthError as e:
            self.audit("deny", self.path, e.msg)
            self._send(e.status, {"error": e.msg})
        except Exception as e:  # noqa: BLE001
            self._send(500, {"error": "internal", "detail": str(e)})

    def audit(self, decision, target, detail="", sub=""):
        # P4 TODO: ship to SIEM (append-only). For now: stdout JSON line.
        print(json.dumps({"ts": int(time.time()), "decision": decision,
                          "sub": sub, "target": target, "detail": detail}), flush=True)

    def route(self):
        path = self.path.split("?", 1)[0]

        if path == "/healthz":
            return self._send(200, b"ok\n", "text/plain")

        registry = load_registry()

        if path == "/skills":
            claims = verify_token(self.headers.get("Authorization"))
            check_dpop(self.headers)
            listing = [{"id": sid, "tier": meta.get("tier", "guarded"),
                        "version": meta.get("version", "0")} for sid, meta in sorted(registry.items())]
            self.audit("allow", path, sub=claims.get("sub", ""))
            return self._send(200, {"skills": listing})

        m = re.match(r"^/skills/([^/]+)/(manifest|bundle)$", path)
        if m:
            skill_id, kind = m.group(1), m.group(2)
            claims = verify_token(self.headers.get("Authorization"))
            check_dpop(self.headers)
            require_scope(claims, f"skill:{skill_id}:read")
            meta = registry.get(skill_id)
            if meta is None:
                raise AuthError(404, "skill not registered")
            base = skill_dir(skill_id)
            files = collect_files(base)
            manifest = build_manifest(skill_id, meta.get("version", "0"), files)
            self.audit("allow", path, sub=claims.get("sub", ""))
            if kind == "manifest":
                return self._send(200, manifest)
            issued_at = int(time.time())
            bundle = dict(manifest)
            bundle["issued_at"] = issued_at
            bundle["files"] = [
                {**fm, "content_b64": base64.b64encode(fb).decode()}
                for fm, (_, fb) in zip(manifest["files"], files)
            ]
            bundle["signature"] = sign_manifest(manifest, issued_at)
            bundle["sig_alg"] = "HS256-HMAC-stub"  # P4: asymmetric
            return self._send(200, bundle)

        raise AuthError(404, "not found")

    do_HEAD = do_GET


def main():
    missing = [k for k, v in {"TOKEN_HS256_SECRET": TOKEN_SECRET,
                              "BUNDLE_HMAC_SECRET": BUNDLE_SECRET}.items() if not v]
    if missing:
        raise SystemExit(f"missing required secrets: {missing}")
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(json.dumps({"msg": "skill-gateway listening", "port": PORT,
                      "issuer": EXPECTED_ISSUER, "aud": GATEWAY_AUDIENCE,
                      "require_dpop": REQUIRE_DPOP}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
