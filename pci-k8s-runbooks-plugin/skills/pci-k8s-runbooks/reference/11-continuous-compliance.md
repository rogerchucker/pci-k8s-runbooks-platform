---
title: Continuous Compliance Validation
slug: continuous-compliance
order: 11
category: Operations
summary: Automate evidence collection and policy validation so the cluster stays audit-ready year-round, not just at assessment time.
pci: ["11.3", "12.11", "2.2.1", "6.5"]
---

# Continuous Compliance Validation

## Purpose & PCI mapping

PCI v4.0 pushes toward **continuous** compliance, not point-in-time. Requirement
**12.11** mandates periodic (at least quarterly) reviews that controls are
operating. This runbook automates posture validation and evidence collection so
the audit is a report you *export*, not a fire-drill.

| PCI Req | What it asks | Mechanism |
|---------|--------------|-----------|
| 12.11 | Quarterly confirmation controls are in place | Scheduled posture scans |
| 11.3 | Vulnerability scanning program | Trivy Operator reports ([Runbook 5](supply-chain)) |
| 2.2.1 | Config standards applied & maintained | kube-bench on a schedule |
| 6.5 | Change control operating | PR/policy gate metrics |

## Prerequisites

- Tools from earlier runbooks deployed: kube-bench, Kyverno, Trivy Operator,
  Falco, SIEM.
- An evidence repository (versioned bucket or git) where reports land dated.

## Procedure

### 1. Schedule the posture scans (quarterly minimum, monthly better)

```yaml
apiVersion: batch/v1
kind: CronJob
metadata: { name: compliance-scan, namespace: compliance }
spec:
  schedule: "0 6 1 * *"        # 06:00 on the 1st of each month
  jobTemplate:
    spec:
      template:
        spec:
          restartPolicy: Never
          serviceAccountName: compliance-scanner
          containers:
            - name: scan
              image: registry.example.com/ops/compliance-scan@sha256:...
              command: ["/bin/sh","-c"]
              args:
                - |
                  kube-bench run --targets node --json   > /out/cis.json
                  kubectl get policyreport -A -o json     > /out/kyverno.json
                  kubectl get vulnerabilityreports -A -o json > /out/vulns.json
                  # upload /out to the dated evidence bucket
```

### 2. Map each control to a live, queryable check

Maintain a control matrix where every PCI control maps to an automated probe:

| Control | Automated check |
|---------|-----------------|
| 1.x segmentation | NetworkPolicy presence + connectivity test ([Runbook 2](network-segmentation)) |
| 2.2 hardening | kube-bench FAIL count == exceptions |
| 3.5 encryption | etcd encryption config / KMS attestation present |
| 6.4 image trust | Kyverno verifyImages report = 0 violations |
| 7/8 access | `kubectl auth can-i` matrix + no human cluster-admin |
| 10 logging | SIEM ingest heartbeat + retention setting |

### 3. Continuously enforce with Kyverno in `Enforce` mode

A policy in `Enforce` mode *is* a continuous control — drift can't enter the
cluster. Periodically confirm no policy was quietly switched to `Audit`:

```bash
kubectl get clusterpolicy -o json \
  | jq -r '.items[] | "\(.metadata.name)\t\(.spec.validationFailureAction)"' \
  | grep -i audit && echo "WARNING: policy in Audit mode" || echo "all Enforce"
```

### 4. Quarterly compliance review (12.11)

Run a scheduled review meeting that walks the control matrix, signs off each
control as operating, and records exceptions/remediation. Output is a signed
attestation stored in the evidence repo.

### 5. Drift & access reviews

- Quarterly RBAC access review ([Runbook 4](rbac-least-privilege), 7.2.4).
- GitOps reconciliation (Argo CD/Flux) so the cluster always matches signed git
  state — any manual change is reverted and flagged (supports 6.5 + 11.5 drift).

## Verification

```bash
# This quarter's evidence bundle exists and is complete:
ls evidence/$(date +%Y-Q)/   # cis.json kyverno.json vulns.json access-matrix.json siem-retention.png

# No policy silently downgraded:
kubectl get clusterpolicy -o json | jq '[.items[]|select(.spec.validationFailureAction!="Enforce")]|length'  # -> 0
```

## Rollback

N/A — this runbook only *observes and reports*. The CronJob scanner is read-only
(its ServiceAccount has list/get, never write).

## Audit evidence

This runbook *produces* the evidence for the whole set:

- Dated quarterly evidence bundles (CIS, policy, vuln, access, logging).
- Signed quarterly review attestation (12.11).
- Control matrix mapping every requirement to a live check.
- Drift-reconciliation history from GitOps.

## Escalation

- A control check fails (e.g. kube-bench regression, policy in Audit) → owning
  runbook's escalation path; track to closure as a finding.
- Evidence bundle missing for a quarter → **Compliance lead** (this is itself an audit gap).

---
**End of series.** Return to the [Overview](overview) for the full index.
