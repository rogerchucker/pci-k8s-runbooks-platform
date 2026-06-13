---
title: Patch & Change Management
slug: patch-change-management
order: 8
category: Operations
summary: Upgrade nodes and the control plane safely, and run controlled change management with rollback for CDE workloads.
pci: ["6.3.3", "6.4", "6.5", "6.5.1", "6.5.2"]
---

# Patch & Change Management

## Purpose & PCI mapping

PCI **6.3.3** requires timely patching; **6.5** requires that changes follow a
controlled process (documentation, authorization, testing, rollback). This
runbook covers node/cluster upgrades and the change-management discipline for
CDE deployments.

| PCI Req | What it asks | Mechanism |
|---------|--------------|-----------|
| 6.3.3 | Patch security updates on a defined clock | Node/control-plane upgrade cadence |
| 6.5.1 | Changes are authorized & documented | Change ticket + PR gate |
| 6.5.2 | Test then production; rollback plan exists | Staging → prod, `rollout undo` |

## Prerequisites

- Maintenance window approved (change ticket).
- A staging cluster/namespace that mirrors CDE config.
- PodDisruptionBudgets on CDE workloads (so drains don't cause outages).

## Procedure

### A. Node OS / kubelet patching (cordon-drain-replace)

For managed node pools, prefer **surge upgrade / node replacement** over
in-place patching — immutable nodes are easier to attest.

```bash
# 1. Cordon and drain one node at a time:
kubectl cordon worker-1
kubectl drain worker-1 --ignore-daemonsets --delete-emptydir-data --timeout=10m

# 2. Replace (managed) or patch (self-managed) the node, then:
kubectl uncordon worker-1

# 3. Confirm workloads rescheduled and healthy before the next node:
kubectl get pods -A -o wide | grep -v Running | grep -v Completed
```

### B. Control-plane / Kubernetes minor upgrade

```bash
# Managed: trigger the provider upgrade one minor version at a time.
# Pre-flight: check for removed APIs your manifests still use.
kubectl get apiservices | grep False     # unhealthy aggregated APIs
# Use 'kubectl-convert' / pluto to find deprecated APIs before upgrading.
```

Never skip minor versions; never run an unsupported version in the CDE (6.3.3).

### C. Application change management (the everyday path)

1. Change starts as a **PR** (links the change ticket → 6.5.1).
2. CI runs scan + sign + policy checks ([Runbook 5](supply-chain)).
3. Deploy to **staging** namespace; run smoke + regression.
4. Deploy to CDE via a controlled rollout:

```yaml
spec:
  strategy:
    rollingUpdate: { maxUnavailable: 0, maxSurge: 1 }
  minReadySeconds: 15
```

```bash
kubectl set image deploy/payments payments=registry.example.com/shop/payments@sha256:NEW -n cde-payments
kubectl rollout status deploy/payments -n cde-payments --timeout=5m
```

### D. PodDisruptionBudget (protect availability during change)

```yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata: { name: payments, namespace: cde-payments }
spec:
  minAvailable: 1
  selector: { matchLabels: { app: payments } }
```

## Verification

```bash
# Rollout healthy and at the intended digest:
kubectl rollout status deploy/payments -n cde-payments
kubectl get deploy payments -n cde-payments -o jsonpath='{.spec.template.spec.containers[0].image}'

# Node fleet on a supported version:
kubectl get nodes -o jsonpath='{range .items[*]}{.status.nodeInfo.kubeletVersion}{"\n"}{end}' | sort -u
```

## Rollback ⚠️

```bash
# Application: immediate revert to the previous ReplicaSet
kubectl rollout undo deploy/payments -n cde-payments
kubectl rollout status deploy/payments -n cde-payments

# Node upgrade gone wrong: cordon the bad node, drain, and let the pool
# scale a replacement; do not force-uncordon an unhealthy node into the CDE.
```

Every CDE change must have a tested rollback *before* it ships (6.5.2).

## Audit evidence

- Change tickets linked to PRs and deploy timestamps (6.5.1).
- Staging test results preceding each prod change (6.5.2).
- Node/control-plane version history showing the patch cadence (6.3.3).
- `kubectl rollout history deploy/... -n cde-...` for the assessment window.

## Escalation

- Drain stuck (PDB blocks eviction, pods won't reschedule) → **Platform on-call**.
- Post-upgrade CDE service degraded → roll back app, open **Incident Response** ([Runbook 10](incident-response)).

---
**Next:** [Backup, DR & Business Continuity](backup-dr).
