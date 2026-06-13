---
title: Incident Response & Forensics
slug: incident-response
order: 10
category: Detection
summary: Detect, contain, and investigate a suspected CDE compromise on Kubernetes while preserving forensic evidence.
pci: ["12.10.1", "12.10.2", "12.10.4", "12.10.5", "10.2"]
---

# Incident Response & Forensics

## Purpose & PCI mapping

PCI **Requirement 12.10** requires a tested incident response plan. This runbook
is the Kubernetes-specific limb of that plan: what to do when a CDE pod, node,
or credential is suspected compromised — containing the threat *without
destroying the evidence*.

| PCI Req | What it asks | This runbook |
|---------|--------------|--------------|
| 12.10.1 | Have & follow an IR plan | The procedure below |
| 12.10.2 | Test the plan annually | Tabletop + this runbook drill |
| 12.10.4 | Trained responders | Roles named below |
| 12.10.5 | Monitoring alerts feed IR | Falco/SIEM alerts → this runbook |

> **Contain, don't destroy.** Your first instinct — `kubectl delete pod` — wipes
> the evidence. Isolate first, snapshot, *then* remediate. If actual cardholder
> data may be exposed, the **card brands and acquirer must be notified**; that is
> a compliance/legal decision, escalate immediately.

## Roles (assign before an incident)

- **Incident Commander** — runs the response, single decision-maker.
- **Platform responder** — executes cluster actions.
- **Compliance/Legal** — breach notification obligations, QSA contact.
- **Comms** — internal/external communication.

## Procedure

### 1. Declare & triage (first 5 minutes)

```bash
kubectl config current-context     # confirm the cluster
# Identify the suspect workload from the alert:
kubectl get pod -n cde-payments <pod> -o wide
kubectl describe pod -n cde-payments <pod>
```

Open an incident channel; assign the Incident Commander.

### 2. Contain — network-isolate the pod (do NOT delete) ⚠️

Apply a deny-all policy targeting just the suspect pod so it can't exfiltrate or
move laterally, while staying alive for forensics.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: { name: quarantine-suspect, namespace: cde-payments }
spec:
  podSelector: { matchLabels: { incident: quarantine } }
  policyTypes: [Ingress, Egress]   # empty rules = deny all
```

```bash
kubectl label pod <pod> -n cde-payments incident=quarantine --overwrite
# Remove it from Service endpoints if not already isolated by the label:
kubectl label pod <pod> -n cde-payments app- --overwrite
```

### 3. Preserve evidence (snapshot before touching)

```bash
# Capture state and logs to the evidence store:
kubectl get pod <pod> -n cde-payments -o yaml > evidence/pod-$(date +%s).yaml
kubectl logs <pod> -n cde-payments --all-containers --previous > evidence/logs.txt
kubectl describe pod <pod> -n cde-payments > evidence/describe.txt
# Snapshot the node's PV/disk via the cloud provider for offline forensics.
# Pull the relevant audit-log window from the SIEM (it's off-cluster & intact).
```

If the node itself is suspect, **cordon** it (don't drain — that reschedules the
attacker's foothold and may destroy state):

```bash
kubectl cordon <node>
```

### 4. Eradicate

- Rotate every credential the pod could read ([Runbook 3](secrets-encryption)) —
  assume all in-namespace secrets are compromised.
- Rebuild from a known-good, signed image ([Runbook 5](supply-chain)).
- Revoke and reissue any service tokens / certificates it held.

### 5. Recover

- Redeploy the clean workload; confirm segmentation & PSS hold.
- Remove the quarantine pod only **after** evidence is preserved.
- Heightened monitoring for a defined watch period.

### 6. Post-incident (within the documented window)

- Root-cause analysis; update controls and these runbooks (12.10.6).
- Compliance decision on breach notification.
- Record lessons learned; schedule the fix work.

## Verification

```bash
# Quarantine actually isolates (run from another pod):
kubectl exec -n cde-orders deploy/orders -- curl -m 5 http://<suspect-ip>:8443  # expect timeout
# Rotated credentials are live and old ones rejected (provider console / app logs).
```

## Audit evidence

- The incident timeline (detection → containment → eradication → recovery).
- Preserved artifacts (pod YAML, logs, disk snapshot, SIEM extract).
- Credential rotation records.
- Post-incident review document (12.10.6).
- Annual IR test record (12.10.2).

## Escalation

- Confirmed/suspected cardholder-data exposure → **Compliance/Legal NOW** (brand + acquirer notification clock starts).
- Multi-node or control-plane compromise → invoke full DR ([Runbook 9](backup-dr)) on a clean cluster.

---
**Next:** [Continuous Compliance Validation](continuous-compliance).
