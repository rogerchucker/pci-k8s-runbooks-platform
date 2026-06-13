#!/usr/bin/env bash
# Build the site, package it into ConfigMaps, and deploy the hardened viewer.
set -euo pipefail
cd "$(dirname "$0")/.."

NS=pci-runbooks

echo "==> Building static site"
node build/build.mjs

echo "==> Syncing runbooks into skill copies (keep them from drifting)"
# Canonical source = runbooks/. Refresh every consumer of that content.
for dest in \
  ../.claude/skills/pci-k8s-runbooks/reference \
  ../pci-k8s-runbooks-plugin/skills/pci-k8s-runbooks/reference; do
  if [ -d "$dest" ]; then
    cp runbooks/*.md "$dest"/ && echo "    synced -> $dest"
  fi
done

echo "==> Applying namespace + workload manifests"
kubectl apply -f k8s/manifests.yaml

echo "==> Packaging site into ConfigMaps (regenerated each deploy)"
# Root-level pages mount at /usr/share/nginx/html; assets mount one level down.
kubectl create configmap runbooks-site-root -n "$NS" \
  $(for f in dist/*.html dist/healthz; do echo --from-file="$f"; done) \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl create configmap runbooks-site-assets -n "$NS" \
  --from-file=dist/assets \
  --dry-run=client -o yaml | kubectl apply -f -

echo "==> Rolling deployment to pick up fresh content"
kubectl rollout restart deploy/runbooks -n "$NS"
kubectl rollout status  deploy/runbooks -n "$NS" --timeout=120s

echo "==> Waiting for LoadBalancer external IP"
for i in $(seq 1 60); do
  IP=$(kubectl get svc runbooks -n "$NS" -o jsonpath='{.status.loadBalancer.ingress[0].ip}' 2>/dev/null || true)
  [ -n "${IP:-}" ] && break
  sleep 5
done

if [ -n "${IP:-}" ]; then
  echo "==> Live at: http://${IP}/"
else
  echo "==> LoadBalancer IP still provisioning; check: kubectl get svc runbooks -n ${NS} -w"
fi
