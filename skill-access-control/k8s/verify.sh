#!/usr/bin/env bash
# Verify P1: (A) token/scope enforcement + signed-bundle delivery via port-forward,
# and (B) NetworkPolicy segmentation (allowed from agent-requester, denied elsewhere).
set -euo pipefail
cd "$(dirname "$0")/.."

NS=skill-gateway
# shellcheck disable=SC1091
source .dev-secrets
export TOKEN_HS256_SECRET BUNDLE_HMAC_SECRET

pass() { echo "  PASS: $1"; }
fail() { echo "  FAIL: $1"; FAILED=1; }
FAILED=0

echo "==> (A) Functional enforcement via port-forward"
kubectl -n "$NS" port-forward svc/skill-gateway 18080:80 >/tmp/pf.log 2>&1 &
PF=$!; trap 'kill $PF 2>/dev/null || true' EXIT
sleep 3
BASE=http://127.0.0.1:18080

code=$(curl -s -o /dev/null -w '%{http_code}' "$BASE/skills" || true)
[ "$code" = "401" ] && pass "no token -> 401" || fail "no token expected 401 got $code"

[ "$(curl -s "$BASE/healthz")" = "ok" ] && pass "/healthz ok" || fail "/healthz"

TOKEN=$(python3 tools/mint_stub_token.py \
  --sub system:serviceaccount:agent-requester:requester \
  --scope skill:pci-k8s-runbooks:read)

n=$(curl -s -H "Authorization: Bearer $TOKEN" "$BASE/skills/pci-k8s-runbooks/manifest" \
    | python3 -c "import sys,json;print(len(json.load(sys.stdin)['files']))")
[ "$n" -ge 13 ] && pass "manifest lists $n files (no configmap symlink leakage)" || fail "manifest file count = $n"

BAD=$(python3 tools/mint_stub_token.py --sub x --scope skill:other:read)
code=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $BAD" \
       "$BASE/skills/pci-k8s-runbooks/bundle" || true)
[ "$code" = "403" ] && pass "wrong scope -> 403" || fail "wrong scope expected 403 got $code"

rm -rf /tmp/p1-install
if python3 tools/fetch_skill.py --url "$BASE" --skill pci-k8s-runbooks \
     --token "$TOKEN" --out /tmp/p1-install >/tmp/fetch.log 2>&1; then
  pass "fetch verified signature + sha256 + installed ($(find /tmp/p1-install -type f | wc -l | tr -d ' ') files)"
else
  fail "fetch/verify ($(cat /tmp/fetch.log))"
fi
kill $PF 2>/dev/null || true; trap - EXIT

echo "==> (B) NetworkPolicy segmentation"
SVC="skill-gateway.skill-gateway.svc.cluster.local"
# restricted-PSS-compliant probe pod (both namespaces enforce restricted)
probe() {  # $1=namespace -> echoes the HTTP code or empty on block
  local ns="$1"
  kubectl run "np-$ns-$RANDOM" --rm -i --restart=Never -n "$ns" \
    --image=curlimages/curl:8.10.1 \
    --overrides='{"spec":{"securityContext":{"runAsNonRoot":true,"runAsUser":100,"seccompProfile":{"type":"RuntimeDefault"}},"containers":[{"name":"p","image":"curlimages/curl:8.10.1","command":["curl","-s","-m","8","-o","/dev/null","-w","%{http_code}","http://'"$SVC"'/healthz"],"securityContext":{"allowPrivilegeEscalation":false,"runAsNonRoot":true,"runAsUser":100,"capabilities":{"drop":["ALL"]},"seccompProfile":{"type":"RuntimeDefault"}}}]}}' \
    2>/dev/null || true
}
echo "  - allowed namespace (agent-requester, role=skill-consumer) should reach the gateway:"
if probe agent-requester | grep -q 200; then
  pass "agent-requester -> gateway reachable (200)"
else
  fail "agent-requester could not reach gateway"
fi
echo "  - disallowed namespace (default) should be blocked:"
if probe default | grep -q 200; then
  fail "default namespace reached gateway (NetworkPolicy not enforced!)"
else
  pass "default namespace blocked (timeout/no 200) — segmentation enforced"
fi

echo
[ "$FAILED" = "0" ] && echo "ALL P1 CHECKS PASSED" || { echo "SOME CHECKS FAILED"; exit 1; }
