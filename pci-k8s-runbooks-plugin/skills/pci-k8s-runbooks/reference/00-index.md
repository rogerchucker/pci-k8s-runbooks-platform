---
title: Overview & How to Use These Runbooks
slug: overview
order: 0
category: Foundations
summary: Scope, audience, and conventions for the PCI-DSS Kubernetes operations runbook set.
pci: ["12.1", "12.10"]
---

# Operating Kubernetes for a PCI-Compliant E-Commerce Platform

This runbook set is the operational playbook for running a **simple e-commerce
application** on Kubernetes inside (or adjacent to) a **PCI DSS v4.0**
Cardholder Data Environment (CDE). It is written for the small platform/SRE team
that owns the cluster end-to-end and needs repeatable, audit-ready procedures.

> **Reality check on scope.** The single most effective PCI control is to *not*
> store, process, or transmit cardholder data yourself. This platform assumes a
> tokenized model: a PCI-DSS Level 1 payment provider (Stripe, Adyen, Braintree)
> handles the PAN via a hosted field / iframe, and your app only ever sees a
> token. That keeps most workloads **out of scope** and shrinks the CDE to the
> handful of services that touch the payment token, order data, or the
> segmentation boundary. Every runbook here is written to *preserve* that small
> CDE.

## Who this is for

- **Platform / SRE engineers** operating the cluster day to day.
- **On-call responders** who need a deterministic procedure at 3 a.m.
- **Compliance / QSA liaisons** collecting evidence for the annual assessment.

## How each runbook is structured

Every runbook follows the same shape so it is usable under pressure:

1. **Purpose & PCI mapping** — what it does and which requirements it satisfies.
2. **Prerequisites** — access, tools, and preconditions.
3. **Procedure** — numbered, copy-pasteable steps.
4. **Verification** — how to prove it worked.
5. **Rollback** — how to undo it safely.
6. **Audit evidence** — exactly what to capture for the assessor.
7. **Escalation** — who to call when it goes wrong.

## Conventions

- `CDE` = Cardholder Data Environment. `OOS` = out of scope.
- Commands assume `kubectl` is pointed at the **right** context. Always run
  `kubectl config current-context` first.
- Namespaces in scope are labelled `pci.scope=cde`. Out-of-scope namespaces are
  labelled `pci.scope=oos`. This label drives NetworkPolicy and admission rules.
- Anything destructive is called out with a ⚠️ marker.

## The runbook series

| # | Runbook | Primary PCI Requirements |
|---|---------|--------------------------|
| 1 | Cluster Hardening & CIS Baseline | 2.2, 1.2 |
| 2 | Network Segmentation & CDE Isolation | 1.2, 1.3, 1.4 |
| 3 | Secrets, Encryption at Rest & in Transit | 3.5, 3.6, 4.2 |
| 4 | Identity, RBAC & Least Privilege | 7.2, 8.2, 8.3 |
| 5 | Image Supply Chain & Vulnerability Management | 6.3, 11.3, 6.2 |
| 6 | Pod Security & Workload Hardening | 2.2, 6.4 |
| 7 | Logging, Monitoring & Audit Trails | 10.2, 10.3, 10.5 |
| 8 | Patch & Change Management | 6.3.3, 6.5 |
| 9 | Backup, DR & Business Continuity | 12.10, 10.7 |
| 10 | Incident Response & Forensics | 12.10 |
| 11 | Continuous Compliance Validation | 11.3, 12.11 |

Read runbook **1** and **2** first — they establish the cluster posture every
other runbook assumes.
