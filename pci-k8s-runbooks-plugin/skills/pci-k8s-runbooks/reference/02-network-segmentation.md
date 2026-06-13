---
title: Network Segmentation & CDE Isolation
slug: network-segmentation
order: 2
category: Network
summary: Use NetworkPolicies and namespace scope labels to isolate the Cardholder Data Environment with a default-deny posture.
pci: ["1.2", "1.3", "1.3.1", "1.3.2", "1.4"]
---

# Network Segmentation & CDE Isolation

## Purpose & PCI mapping

PCI DSS **Requirement 1** is about controlling traffic into and out of the CDE.
In Kubernetes, the firewall is the **NetworkPolicy**. Proper segmentation also
*reduces scope*: anything provably unable to reach the CDE can be argued
out of scope, shrinking your assessment.

| PCI Req | What it asks | Mechanism |
|---------|--------------|-----------|
| 1.2.1 | Restrict traffic to that which is necessary | Default-deny + explicit allow NetworkPolicies |
| 1.3.1 | Inbound traffic to CDE restricted | Ingress policies scoped by label |
| 1.3.2 | Outbound traffic from CDE restricted | Egress policies + egress allowlist |
| 1.4 | Controls between trusted/untrusted networks | OOS→CDE traffic denied by default |

> **Prerequisite: a CNI that enforces policy.** NetworkPolicy objects are inert
> unless your CNI enforces them (Calico, Cilium, DO's Cilium-based CNI, etc.).
> Verify before trusting any policy — see step 1.

## Prerequisites

- Namespaces labelled per [Runbook 1](cluster-hardening) (`pci.scope=cde|oos`).
- A policy-enforcing CNI.
- `kubectl` with permission to manage `networkpolicies` in CDE namespaces.

## Procedure

### 1. Prove the CNI actually enforces policy

```bash
kubectl create ns np-test
kubectl label ns np-test pci.scope=oos
kubectl run probe --image=nicolaka/netshoot -n np-test --restart=Never -- sleep 3600
# Apply a deny-all to np-test then confirm the probe loses egress.
```

If a deny-all does **not** stop traffic, **stop** — your "segmentation" is
imaginary. Escalate to fix the CNI before proceeding.

### 2. Default-deny every CDE namespace ⚠️

This is the keystone. Apply to each `pci.scope=cde` namespace.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-all
  namespace: cde-payments
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
```

Apply it, then add back **only** what is necessary.

### 3. Allow DNS egress (almost everything needs it)

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-dns
  namespace: cde-payments
spec:
  podSelector: {}
  policyTypes: [Egress]
  egress:
    - to:
        - namespaceSelector:
            matchLabels: { kubernetes.io/metadata.name: kube-system }
      ports:
        - { protocol: UDP, port: 53 }
        - { protocol: TCP, port: 53 }
```

### 4. Allow the necessary CDE service-to-service paths

Example: the `payments` API may receive traffic only from the `orders` service
and the ingress gateway, and may egress only to the database and the payment
provider.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: payments-allow
  namespace: cde-payments
spec:
  podSelector:
    matchLabels: { app: payments }
  policyTypes: [Ingress, Egress]
  ingress:
    - from:
        - podSelector: { matchLabels: { app: orders } }
        - namespaceSelector: { matchLabels: { app.kubernetes.io/name: ingress-nginx } }
      ports: [{ protocol: TCP, port: 8443 }]
  egress:
    - to: [{ podSelector: { matchLabels: { app: payments-db } } }]
      ports: [{ protocol: TCP, port: 5432 }]
```

### 5. Restrict egress to the payment provider explicitly

Outbound PAN-token traffic must go *only* to the provider. Because pod egress
can't target FQDNs natively, pin the provider's published CIDR (or use Cilium
`toFQDNs` / an egress gateway).

```yaml
  egress:
    - to: [{ ipBlock: { cidr: 203.0.113.0/24 } }]   # provider's documented range
      ports: [{ protocol: TCP, port: 443 }]
```

### 6. Hard-deny OOS → CDE

OOS namespaces must never reach the CDE. The CDE default-deny already blocks
this on ingress; assert it explicitly for clarity and audit.

## Verification

```bash
# From an OOS pod, the CDE service must be unreachable:
kubectl run probe --rm -it --image=nicolaka/netshoot -n default -- \
  curl -m 5 https://payments.cde-payments.svc:8443   # expect timeout

# From the allowed 'orders' pod, it must succeed:
kubectl exec -n cde-orders deploy/orders -- curl -m 5 -sk https://payments.cde-payments.svc:8443/healthz
```

List effective policies for the audit:

```bash
kubectl get netpol -n cde-payments -o wide
```

## Rollback ⚠️

Removing `default-deny-all` re-opens the namespace. Never do this in production
to "debug" — instead add a *narrow, time-boxed* allow policy and delete it after.

```bash
kubectl delete netpol payments-allow -n cde-payments   # remove a specific rule only
```

## Audit evidence

- `kubectl get netpol -A -o yaml` snapshot (dated, stored in evidence repo).
- The CNI-enforcement proof from step 1.
- A network diagram showing CDE/OOS boundaries that matches the policies.
- Connectivity test output (allowed succeeds, denied times out).

## Escalation

- CNI not enforcing → **Platform on-call** (segmentation is non-functional, treat as P1).
- Provider CIDR changed / egress to provider failing → **Payments owner + Compliance**.

---
**Next:** [Secrets, Encryption at Rest & in Transit](secrets-encryption).
