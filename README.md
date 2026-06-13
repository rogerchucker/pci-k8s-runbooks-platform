# PCI-K8s Runbooks Platform

Operating **Kubernetes** for a **PCI DSS v4.0**–compliant, simple/tokenized
**e-commerce** application — a set of operational runbooks, a web app that
serves them, a Claude Code plugin that packages them as an agent Skill, and a
reference design + working enforcement point for **access-controlling** that
Skill for in-cluster agents.

Everything here is built to **practice what it documents**: every deployed
component runs non-root, read-only-rootfs, with dropped capabilities, resource
limits, default-deny NetworkPolicies, and the `restricted` Pod Security Standard.

## Contents

| Path | What it is |
|------|-----------|
| [`pci-runbooks/`](pci-runbooks/) | 12 PCI-DSS Kubernetes operations runbooks (markdown) + a static-site generator + hardened nginx deployment. The runbooks are the source of truth. |
| [`.claude/skills/pci-k8s-runbooks/`](.claude/skills/pci-k8s-runbooks/) | The runbooks packaged as a project-scoped Claude Code **Skill** (routing `SKILL.md` + bundled `reference/`). |
| [`pci-k8s-runbooks-plugin/`](pci-k8s-runbooks-plugin/) | The same Skill packaged as a distributable Claude Code **plugin** (and its own marketplace) so other agents can install it. |
| [`skill-access-control/`](skill-access-control/) | Design + **P1 Skill Gateway**: access-controlled delivery of the Skill to in-cluster agents (request/approve flow, signed bundles, hardened enforcement point). |

## The runbook series (PCI DSS v4.0)

Cluster Hardening · Network Segmentation & CDE Isolation · Secrets/Encryption ·
RBAC & Least Privilege · Image Supply Chain · Pod Security · Logging & Audit ·
Patch & Change Management · Backup/DR · Incident Response · Continuous Compliance.

Each follows a fixed shape: *Purpose & PCI mapping → Prerequisites → Procedure →
Verification → Rollback → Audit evidence → Escalation.*

## Quick starts

- **Build + deploy the runbook web app:** `cd pci-runbooks && npm install && ./k8s/deploy.sh`
- **Install the Skill as a plugin (in another agent):** `/plugin marketplace add <owner>/<repo>` then `/plugin install pci-k8s-runbooks@pci-k8s` — see [plugin README](pci-k8s-runbooks-plugin/README.md).
- **Deploy + verify the Skill Gateway:** `cd skill-access-control && ./k8s/deploy.sh && ./k8s/verify.sh`

## Status

- Runbooks + web app: complete & deployed.
- Skill + plugin: complete.
- Skill access control: **design done**, **P1 (enforcement point) built & verified**; P2–P5 (IdP CIBA flow, OPA tiers, approver agent, DPoP/mTLS, agent integration) are roadmapped in [`skill-access-control/DESIGN.md`](skill-access-control/DESIGN.md).

## A note on scope

These runbooks are a strong, practical baseline aligned to PCI DSS v4.0 — **not**
a substitute for a formal assessment. Validate scope and controls with your QSA.

## License

MIT — see [LICENSE](LICENSE).
