---
title: Pod Security & Workload Hardening
slug: pod-security
order: 6
category: Software Integrity
summary: Enforce the restricted Pod Security Standard and per-workload hardening so a compromised container cannot pivot.
pci: ["2.2", "2.2.6", "6.4.1", "7.2"]
---

# Pod Security & Workload Hardening

## Purpose & PCI mapping

A hardened pod limits the blast radius when (not if) a workload is compromised.
PCI **2.2** (secure configuration) and **6.4** (protect from threats) map
directly onto the Kubernetes **Pod Security Standards (PSS)** and per-pod
`securityContext`.

| PCI Req | What it asks | Mechanism |
|---------|--------------|-----------|
| 2.2.6 | Secure system parameters | `restricted` PSS, drop capabilities |
| 6.4.1 | Protect public-facing apps from attack | Read-only FS, non-root, seccomp |
| 7.2 | Least privilege | No privileged pods, no hostPath in CDE |

## Prerequisites

- Pod Security Admission enabled (built-in since k8s 1.25).
- CDE namespaces labelled (`pci.scope=cde`).

## Procedure

### 1. Enforce the `restricted` PSS on every CDE namespace

```bash
kubectl label ns cde-payments \
  pod-security.kubernetes.io/enforce=restricted \
  pod-security.kubernetes.io/enforce-version=latest \
  pod-security.kubernetes.io/audit=restricted \
  pod-security.kubernetes.io/warn=restricted --overwrite
```

`restricted` forbids privilege escalation, host namespaces, hostPath volumes,
and requires non-root + seccomp. This single label blocks the most common
container-escape primitives.

### 2. The hardened pod template (apply to every CDE workload)

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: payments
  namespace: cde-payments
spec:
  template:
    spec:
      automountServiceAccountToken: false
      serviceAccountName: payments
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        fsGroup: 10001
        seccompProfile: { type: RuntimeDefault }
      containers:
        - name: payments
          image: registry.example.com/shop/payments@sha256:9b2c...
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            privileged: false
            capabilities: { drop: ["ALL"] }
          resources:
            requests: { cpu: 100m, memory: 128Mi }
            limits:   { cpu: 500m, memory: 256Mi }
          volumeMounts:
            - { name: tmp, mountPath: /tmp }
      volumes:
        - { name: tmp, emptyDir: {} }
```

Key controls: **non-root**, **read-only root FS** (writes go to an explicit
`emptyDir`), **all capabilities dropped**, **no privilege escalation**,
**resource limits** (prevents noisy-neighbour DoS — availability is in scope too).

### 3. Backstop PSS with Kyverno for the controls PSS misses

PSS does not cap resources or forbid `:latest`. Add policy:

```yaml
apiVersion: kyverno.io/v1
kind: ClusterPolicy
metadata: { name: require-limits-and-probes }
spec:
  validationFailureAction: Enforce
  rules:
    - name: require-resource-limits
      match: { any: [{ resources: { kinds: [Pod], namespaceSelector: { matchLabels: { pci.scope: cde } } } }] }
      validate:
        message: "CDE containers must set CPU/memory limits"
        pattern:
          spec:
            containers:
              - resources: { limits: { memory: "?*", cpu: "?*" } }
```

### 4. Forbid host access in the CDE

No `hostNetwork`, `hostPID`, `hostPath`, or `hostPort` in CDE pods — `restricted`
PSS already enforces this; verify nothing carries an exception.

## Verification

```bash
# A privileged pod must be REJECTED:
kubectl run bad --image=busybox -n cde-payments \
  --overrides='{"spec":{"containers":[{"name":"bad","image":"busybox","securityContext":{"privileged":true}}]}}'
# expect: violates PodSecurity "restricted"

# Confirm running CDE pods are non-root + read-only FS:
kubectl get pods -n cde-payments -o json | jq -r '.items[].spec.containers[] |
  "\(.name)\tRO=\(.securityContext.readOnlyRootFilesystem)\tNoPrivEsc=\(.securityContext.allowPrivilegeEscalation)"'
```

## Rollback

- If `restricted` blocks a legitimate workload, do **not** drop to `privileged`.
  Fix the workload (set the securityContext) or, only if truly necessary,
  isolate that workload in its own namespace at `baseline` with a documented,
  signed-off exception and compensating controls.

## Audit evidence

- `kubectl get ns -L pod-security.kubernetes.io/enforce` (proves enforcement level per namespace).
- Kyverno `policyreport` showing zero violations in CDE.
- The standard hardened Deployment template stored in git (config standard, 2.2).
- Exception register for any `baseline` namespace.

## Escalation

- Legitimate CDE workload incompatible with `restricted` → **Platform + Security** to design compensating controls, never silently downgrade.

---
**Next:** [Logging, Monitoring & Audit Trails](logging-monitoring).
