---
title: Logging, Monitoring & Audit Trails
slug: logging-monitoring
order: 7
category: Detection
summary: Capture the Kubernetes audit log, ship tamper-evident logs to a SIEM with 12-month retention, and alert on CDE-relevant events.
pci: ["10.2", "10.3", "10.4", "10.5", "10.6", "10.7"]
---

# Logging, Monitoring & Audit Trails

## Purpose & PCI mapping

PCI **Requirement 10** is the most container-specific requirement: log all
access to the CDE, protect those logs from tampering, review them, and keep them
for **12 months** (3 months immediately available).

| PCI Req | What it asks | Mechanism |
|---------|--------------|-----------|
| 10.2 | Log all access & admin actions | API server audit policy + app logs |
| 10.3 | Capture who/what/when/where for each event | Audit log fields |
| 10.5 | Protect logs from alteration | Ship off-cluster, append-only/WORM |
| 10.6 | Time synchronization | NTP on all nodes |
| 10.7 | Retain ≥12 months | SIEM retention policy |

> **A log only on the cluster is not an audit trail.** An attacker with cluster
> access can delete it. Logs must leave the cluster to an append-only store
> (10.5). That is the whole point of the SIEM in this design.

## Prerequisites

- API server audit logging enabled (self-managed) or provider audit-log export.
- A log shipper (Vector / Fluent Bit) and a SIEM/log store (Loki, Splunk,
  OpenSearch, cloud-native) with ≥12-month retention.
- NTP/chrony confirmed on all nodes (10.6).

## Procedure

### 1. Define the API server audit policy

```yaml
apiVersion: audit.k8s.io/v1
kind: Policy
rules:
  # Full request+response for secrets & RBAC changes in the CDE
  - level: RequestResponse
    namespaces: ["cde-payments", "cde-orders"]
    resources:
      - { group: "", resources: ["secrets", "configmaps"] }
      - { group: "rbac.authorization.k8s.io", resources: ["*"] }
  # Metadata for everything else
  - level: Metadata
    omitStages: ["RequestReceived"]
```

Wire it in: `--audit-policy-file=/etc/kubernetes/audit-policy.yaml
--audit-log-maxage=30 --audit-log-maxbackup=10`. (Managed clusters: enable audit
log export to your SIEM in the provider console.)

### 2. Ship logs off-cluster immediately (10.5)

Deploy Fluent Bit as a DaemonSet to forward node/pod logs **and** the audit log
to the SIEM. Forward over TLS; the SIEM bucket is **write-once / append-only**.

```bash
helm upgrade --install fluent-bit fluent/fluent-bit -n logging --create-namespace \
  --set config.outputs='[OUTPUT]
    Name  loki
    Match *
    Host  loki.logging.svc
    tls   on'
```

### 3. Verify time sync on every node (10.6)

```bash
kubectl get nodes -o name | while read n; do
  kubectl debug "$n" -it --image=busybox -- sh -c 'date -u' ; done
# All within a few seconds; ensure chrony/systemd-timesyncd is active on nodes.
```

### 4. Alert on the CDE-relevant events (10.4 review = automated)

Build alerts (Prometheus/Alertmanager + Loki) for, at minimum:

- `exec`/`attach`/`port-forward` into a CDE pod.
- Any `get`/`list` on `secrets` in a CDE namespace.
- RBAC changes (binding to admin/cluster-admin).
- Break-glass binding creation ([Runbook 4](rbac-least-privilege)).
- Pod admission denials in the CDE (failed image trust / PSS).
- Authentication failures spike.

```logql
{job="kube-audit"} | json
  | objectRef_namespace=~"cde-.*" and verb="create"
  and objectRef_resource="pods" and requestURI=~".*exec.*"
```

### 5. Runtime threat detection

Deploy **Falco** to catch behaviours logs miss (shell in container, unexpected
outbound connection, write to a read-only path). Route Falco alerts to the same
SIEM and on-call.

## Verification

```bash
# Generate an auditable event, then confirm it landed in the SIEM:
kubectl get secret -n cde-payments provider-key >/dev/null 2>&1 || true
# Query the SIEM for that 'get secrets' event within ~1 min. It MUST be present.

# Confirm retention policy on the log store is >= 365 days (SIEM console / API).
```

## Rollback

Logging is never rolled back. If the shipper misbehaves and floods the SIEM,
throttle the Fluent Bit config — never disable forwarding of the **audit** stream.

## Audit evidence

- Audit policy file + sample audit records showing who/what/when/where (10.3).
- SIEM retention configuration screenshot (≥365 days) (10.7).
- Evidence logs are off-cluster and append-only/WORM (10.5).
- Alert rule definitions + a sample fired alert (10.4).
- NTP status from nodes (10.6).

## Escalation

- Log pipeline down >1h → **Platform on-call** (you are blind; PCI 10 gap) — P1.
- Suspicious event (unexpected secret access, shell in CDE pod) → **Incident Response** ([Runbook 10](incident-response)).

---
**Next:** [Patch & Change Management](patch-change-management).
