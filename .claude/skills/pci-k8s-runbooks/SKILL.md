---
name: pci-k8s-runbooks
description: >-
  Authoritative reference for operating Kubernetes under PCI DSS v4.0 for a
  simple/tokenized e-commerce platform. INVOKE THIS SKILL when answering
  operational or compliance questions about: CDE network segmentation &
  NetworkPolicies (Req 1); etcd encryption, secrets, KMS, TLS in transit (Req
  3/4); RBAC, least privilege, MFA, break-glass (Req 7/8); image scanning,
  signing, admission control, vuln/patch SLAs (Req 6/11); Pod Security Standards
  & workload hardening (Req 2/6); audit logging, SIEM retention, Falco (Req 10);
  node/cluster upgrades & change management (Req 6); backup/DR/restore testing
  (Req 12.10); incident response & forensics on k8s (Req 12.10); and continuous
  compliance evidence collection (Req 11/12). Use it whenever a question maps a
  PCI requirement to a Kubernetes control, or asks "how do we stay PCI-compliant
  on k8s for X". Answers cite the specific runbook and PCI requirement.
---

# PCI-DSS Kubernetes Operations Runbooks

This skill answers questions from a curated set of operational runbooks for
running a **PCI DSS v4.0**–compliant **simple e-commerce** app on Kubernetes.
The runbooks assume a **tokenized payment model** (a Level-1 provider handles the
PAN; the platform only sees tokens), which keeps the Cardholder Data Environment
(CDE) small. Preserve that assumption in answers.

## How to use this skill

1. **Route the question** to the right runbook(s) using the index below — match
   on topic *and* PCI requirement number.
2. **Read only the runbook file(s) you need** from `reference/` (don't load all
   of them). Each file is self-contained with: Purpose & PCI mapping →
   Prerequisites → Procedure → Verification → Rollback → Audit evidence →
   Escalation.
3. **Answer with citations.** Name the runbook and the PCI requirement(s) you're
   relying on (e.g. "per *Network Segmentation* (Req 1.3), apply a default-deny
   NetworkPolicy…"). Prefer the runbook's exact commands/manifests over
   improvising.
4. **State the guardrail** when relevant: this is a strong practical baseline,
   not a substitute for a formal QSA assessment of the org's actual scope.

## Runbook index

| Topic / when to read | PCI Req | File |
|---|---|---|
| Overview, scope, conventions, tokenized model | 12.1 | `reference/00-index.md` |
| CIS benchmark, kube-bench, control-plane flags, version policy | 2.2, 6.3 | `reference/01-cluster-hardening.md` |
| CDE isolation, default-deny, NetworkPolicy, egress to provider | 1.2–1.4 | `reference/02-network-segmentation.md` |
| etcd encryption-at-rest, KMS, External Secrets, cert-manager/TLS, key rotation | 3.5–3.7, 4.2 | `reference/03-secrets-encryption.md` |
| RBAC least privilege, OIDC/MFA, ServiceAccounts, break-glass, access reviews | 7.2, 8.2–8.6 | `reference/04-rbac-least-privilege.md` |
| Image scanning (Trivy), Cosign signing, Kyverno admission, vuln/patch SLAs | 6.2–6.4, 11.3 | `reference/05-supply-chain.md` |
| Pod Security Standards (restricted), securityContext, resource limits | 2.2, 6.4 | `reference/06-pod-security.md` |
| API audit policy, ship logs off-cluster, SIEM 12-mo retention, Falco, alerts, NTP | 10.2–10.7 | `reference/07-logging-monitoring.md` |
| Node/cluster upgrades, drain, rolling deploys, change control, rollback | 6.3, 6.5 | `reference/08-patch-change-management.md` |
| Velero backups, encrypted storage, RTO/RPO, quarterly restore test | 10.7, 12.10 | `reference/09-backup-dr.md` |
| Incident response, contain-don't-delete, forensics, eradication, breach notify | 12.10 | `reference/10-incident-response.md` |
| Continuous posture scans, control matrix, evidence bundles, quarterly review | 11.3, 12.11 | `reference/11-continuous-compliance.md` |

## Notes

- The runbooks in `reference/` are a bundled copy. The canonical source (and the
  deployed web app) lives in `pci-runbooks/`. To refresh after editing the
  source: `cp pci-runbooks/runbooks/*.md .claude/skills/pci-k8s-runbooks/reference/`.
- If a question falls outside these eleven domains (e.g. application-layer code,
  a non-k8s control), say so rather than stretching a runbook to fit.
