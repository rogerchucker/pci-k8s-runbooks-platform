# PCI-K8s Runbooks

A series of operational runbooks for running a **PCI DSS v4.0**–compliant,
**simple e-commerce** application on Kubernetes — compiled into a static web app
and deployed onto the `do-nyc1-simple-dev-cluster`.

**Live:** http://138.197.224.62/ (LoadBalancer in namespace `pci-runbooks`)

## What's here

```
runbooks/        # 12 markdown runbooks (the source of truth)
build/           # static-site generator (build.mjs) + style.css + app.js
dist/            # generated site (rebuilt on each deploy; gitignore-able)
k8s/             # hardened manifests + deploy.sh
```

### The runbook series

| # | Runbook | PCI Requirements |
|---|---------|------------------|
| — | Overview & how to use | 12.1 |
| 1 | Cluster Hardening & CIS Baseline | 2.2 |
| 2 | Network Segmentation & CDE Isolation | 1.2–1.4 |
| 3 | Secrets, Encryption at Rest & in Transit | 3.5–3.7, 4.2 |
| 4 | Identity, RBAC & Least Privilege | 7.2, 8.2–8.6 |
| 5 | Image Supply Chain & Vulnerability Mgmt | 6.2–6.4, 11.3 |
| 6 | Pod Security & Workload Hardening | 2.2, 6.4 |
| 7 | Logging, Monitoring & Audit Trails | 10.2–10.7 |
| 8 | Patch & Change Management | 6.3, 6.5 |
| 9 | Backup, DR & Business Continuity | 10.7, 12.10 |
| 10 | Incident Response & Forensics | 12.10 |
| 11 | Continuous Compliance Validation | 11.3, 12.11 |

Each runbook follows a fixed shape: **Purpose & PCI mapping → Prerequisites →
Procedure → Verification → Rollback → Audit evidence → Escalation.**

## Build & deploy

```bash
npm install            # one-time: installs `marked` (build-only dependency)
node build/build.mjs   # markdown -> dist/ static site
./k8s/deploy.sh        # build + package into ConfigMaps + apply + wait for LB IP
```

`deploy.sh` regenerates the site, packs it into two ConfigMaps
(`runbooks-site-root`, `runbooks-site-assets`), applies the manifests, rolls the
deployment, and prints the external IP. No container registry required — the
static files ride in ConfigMaps served by stock `nginx-unprivileged`.

## The app practices what it documents

The viewer is informational (no cardholder data) so it lives in its own
**out-of-scope** namespace — but it still applies the controls from Runbooks 2
and 6 to itself, as a working reference:

- `restricted` Pod Security Standard enforced on the namespace
- non-root (uid 101), `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`,
  all Linux capabilities dropped, `seccompProfile: RuntimeDefault`
- default-deny NetworkPolicy + explicit DNS-egress / HTTP-ingress allows
- CPU/memory requests & limits, 2 replicas, PodDisruptionBudget, topology spread
- `automountServiceAccountToken: false`
- nginx security headers (CSP, X-Frame-Options DENY, nosniff) + `server_tokens off`

## Editing content

Edit or add a markdown file in `runbooks/` (include the YAML frontmatter:
`title, slug, order, category, summary, pci`), then re-run `./k8s/deploy.sh`.
The sidebar, search index, and prev/next pager regenerate automatically.

> These runbooks are a strong, practical baseline aligned to PCI DSS v4.0. They
> are not a substitute for a formal assessment — validate scope and controls
> with your QSA.
