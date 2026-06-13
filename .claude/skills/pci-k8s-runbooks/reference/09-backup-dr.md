---
title: Backup, DR & Business Continuity
slug: backup-dr
order: 9
category: Operations
summary: Back up cluster state and persistent data with encryption, test restores, and document RTO/RPO for the CDE.
pci: ["10.7", "12.10.1", "3.5", "9.4.1"]
---

# Backup, DR & Business Continuity

## Purpose & PCI mapping

Backups protect availability and the integrity of audit data. PCI touches this
through log retention (10.7), incident recovery (12.10), and the requirement
that backup media holding sensitive data be protected (3.5, 9.4).

| PCI Req | What it asks | Mechanism |
|---------|--------------|-----------|
| 12.10.1 | Recover from an incident | Tested restore runbook, RTO/RPO |
| 10.7 | Retain audit data | Backups of the log store / SIEM |
| 3.5 / 9.4 | Protect stored sensitive data, incl. backups | Encrypted, access-controlled backups |

> **An untested backup is a hope, not a control.** PCI assessors will ask for
> evidence of a *successful restore test*. Schedule one every quarter.

## Prerequisites

- **Velero** (or provider backup) for cluster state + PV snapshots.
- An encrypted, access-restricted object store (separate cloud account/region ideal).
- Documented **RTO** (recovery time objective) and **RPO** (recovery point objective).

## Procedure

### 1. Install Velero with encrypted backup storage

```bash
velero install \
  --provider aws \
  --bucket cde-backups \
  --secret-file ./credentials \
  --backup-location-config region=nyc3,s3Url=https://backups.example.com \
  --use-volume-snapshots=true
# Ensure server-side encryption (SSE/KMS) is ON for the bucket (3.5).
```

### 2. Schedule backups (cluster state + CDE volumes)

```yaml
apiVersion: velero.io/v1
kind: Schedule
metadata: { name: cde-daily, namespace: velero }
spec:
  schedule: "0 2 * * *"
  template:
    includedNamespaces: ["cde-payments", "cde-orders"]
    snapshotVolumes: true
    ttl: 720h        # 30 days of rolling backups
    storageLocation: default
```

### 3. Back up the data plane (databases) properly

Volume snapshots are crash-consistent, not application-consistent. For the
order/payment-token database, also run a logical dump (`pg_dump`) on a schedule
and store it encrypted. Never store PAN; if order records contain a provider
token, that store is in scope — encrypt and access-control it.

### 4. Document and protect RTO/RPO

| Tier | RPO | RTO |
|------|-----|-----|
| CDE database | 15 min (PITR/WAL) | 1 hour |
| CDE stateless services | n/a (redeploy from git) | 30 min |
| Audit/log store | 24 h | 4 hours |

### 5. Quarterly restore test ⚠️ (the part people skip)

```bash
# Restore into an isolated namespace — NEVER over the live CDE:
velero restore create cde-restore-test \
  --from-backup cde-daily-20260613 \
  --namespace-mappings cde-payments:cde-restore-test
kubectl get pods -n cde-restore-test
# Validate data integrity, then tear down the test namespace.
kubectl delete ns cde-restore-test
```

## Verification

```bash
# Backups are completing, not silently failing:
velero backup get | head
velero backup describe cde-daily-$(date +%Y%m%d) --details | grep Phase   # Completed

# The most recent restore test passed (record date + result in evidence repo).
```

## Rollback / Recovery

This runbook *is* the recovery path. In a real disaster:

1. Stand up a clean, hardened cluster ([Runbook 1](cluster-hardening)).
2. Reapply platform policies (NetworkPolicy, RBAC, PSS, admission) from git.
3. `velero restore create --from-backup <latest-good>`.
4. Restore the database from the latest encrypted dump / PITR.
5. Verify segmentation and access controls *before* taking traffic.

## Audit evidence

- Backup schedule + recent successful backup listing (12.10.1).
- Bucket encryption + access policy proving backups are protected (3.5, 9.4).
- **Dated quarterly restore-test results** (the key evidence).
- Documented RTO/RPO approved by the business.

## Escalation

- Backups failing >24h → **Platform on-call** (RPO at risk).
- Restore test fails → **Platform + Compliance**; a failed restore is a 12.10 gap to remediate.

---
**Next:** [Incident Response & Forensics](incident-response).
