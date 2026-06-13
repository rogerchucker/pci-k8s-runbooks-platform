#!/usr/bin/env bash
# Deploy the P1 Skill Gateway: generate secrets + code/config/content ConfigMaps,
# apply the hardened manifests, and roll out. Run verify.sh afterwards to test.
set -euo pipefail
cd "$(dirname "$0")/.."          # -> skill-access-control/

NS=skill-gateway
SKILL_SRC="../.claude/skills/pci-k8s-runbooks"   # canonical skill content

echo "==> Applying namespaces + workload manifests"
kubectl apply -f k8s/manifests.yaml

echo "==> Generating dev stub secrets (HS256 token key + bundle HMAC key)"
# P1 stub only. P2 replaces token verification with agent-idp JWKS; P4 makes
# bundle signing asymmetric. We persist the secrets locally (gitignored) so
# verify.sh can mint a matching token and verify bundles.
if [ ! -f .dev-secrets ]; then
  {
    echo "TOKEN_HS256_SECRET=$(openssl rand -hex 32)"
    echo "BUNDLE_HMAC_SECRET=$(openssl rand -hex 32)"
  } > .dev-secrets
  echo "    wrote .dev-secrets"
fi
# shellcheck disable=SC1091
source .dev-secrets

kubectl create secret generic skill-gateway-secrets -n "$NS" \
  --from-literal=token-hs256="$TOKEN_HS256_SECRET" \
  --from-literal=bundle-hmac="$BUNDLE_HMAC_SECRET" \
  --dry-run=client -o yaml | kubectl apply -f -

echo "==> Packaging gateway code + config into ConfigMaps"
kubectl create configmap skill-gateway-code -n "$NS" \
  --from-file=app.py=gateway/app.py \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl create configmap skill-gateway-config -n "$NS" \
  --from-file=registry.json=gateway/registry.json \
  --dry-run=client -o yaml | kubectl apply -f -

echo "==> Packaging skill content into ConfigMaps (root + reference)"
kubectl create configmap skill-content-pci-k8s-runbooks-root -n "$NS" \
  --from-file="$SKILL_SRC/SKILL.md" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl create configmap skill-content-pci-k8s-runbooks-ref -n "$NS" \
  --from-file="$SKILL_SRC/reference" \
  --dry-run=client -o yaml | kubectl apply -f -

echo "==> Rolling deployment"
kubectl rollout restart deploy/skill-gateway -n "$NS"
kubectl rollout status  deploy/skill-gateway -n "$NS" --timeout=120s

echo "==> Done. Service (ClusterIP, internal):"
kubectl get svc skill-gateway -n "$NS"
echo "Run ./k8s/verify.sh to test enforcement + segmentation."
