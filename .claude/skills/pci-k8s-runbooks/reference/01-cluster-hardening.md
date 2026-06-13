---
title: Cluster Hardening & CIS Baseline
slug: cluster-hardening
order: 1
category: Foundations
summary: Establish a hardened control plane and node baseline using the CIS Kubernetes Benchmark before any CDE workload is admitted.
pci: ["2.2", "2.2.1", "1.2.5", "6.3"]
---

# Cluster Hardening & CIS Baseline

## Purpose & PCI mapping

PCI DSS **Requirement 2.2** mandates that system components be configured
according to industry-accepted hardening standards. For Kubernetes the
accepted standard is the **CIS Kubernetes Benchmark**. This runbook brings a
new (or existing) cluster to a known-good baseline and produces the evidence a
QSA expects under 2.2.1 ("configuration standards are applied").

| PCI Req | What it asks | How this runbook satisfies it |
|---------|--------------|-------------------------------|
| 2.2.1 | Configuration standards exist and are applied | CIS Benchmark via `kube-bench`, version-pinned |
| 2.2.4 | Only necessary services enabled | Disable anonymous auth, profiling, insecure ports |
| 2.2.5 | Insecure services removed or justified | Audited via kube-bench FAIL list |
| 6.3 | Components are at supported, patched versions | Node/control-plane version policy below |

## Prerequisites

- `kubectl` with `cluster-admin` on the target cluster.
- `kube-bench` (run as a Job in-cluster — no node SSH needed on managed clusters).
- A change ticket — hardening changes the control-plane posture.

> **Managed clusters (DOKS/EKS/GKE/AKS).** You do **not** control the control
> plane files; the provider attests to those CIS controls in their own PCI
> AOC (Attestation of Compliance). Collect the provider AOC as evidence and
> focus this runbook on the **node** and **workload** controls you *do* own.

## Procedure

### 1. Confirm you are on the right cluster

```bash
kubectl config current-context
kubectl get nodes -o wide
```

### 2. Pin and record the Kubernetes version

PCI 6.3 requires supported software. Record the running version and confirm it
is inside the upstream support window (latest three minor releases).

```bash
kubectl version -o json | jq '.serverVersion.gitVersion'
kubectl get nodes -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.status.nodeInfo.kubeletVersion}{"\n"}{end}'
```

### 3. Run the CIS Benchmark with kube-bench

```bash
kubectl apply -f - <<'EOF'
apiVersion: batch/v1
kind: Job
metadata:
  name: kube-bench
  namespace: kube-system
spec:
  template:
    spec:
      hostPID: true
      restartPolicy: Never
      containers:
        - name: kube-bench
          image: aquasec/kube-bench:v0.10.7
          command: ["kube-bench", "run", "--targets", "node", "--json"]
          volumeMounts:
            - { name: var-lib-kubelet, mountPath: /var/lib/kubelet, readOnly: true }
            - { name: etc-kubernetes,  mountPath: /etc/kubernetes,  readOnly: true }
      volumes:
        - { name: var-lib-kubelet, hostPath: { path: /var/lib/kubelet } }
        - { name: etc-kubernetes,  hostPath: { path: /etc/kubernetes } }
EOF

kubectl logs -n kube-system job/kube-bench > kube-bench-$(date +%F).json
```

### 4. Triage every FAIL and WARN

```bash
jq -r '.Controls[].tests[].results[] | select(.status=="FAIL") | "\(.test_number)\t\(.test_desc)"' \
  kube-bench-$(date +%F).json
```

For each FAIL, either **remediate** or record a **compensating control** with
sign-off. Do not leave a FAIL untracked — an unexplained FAIL is an audit finding.

### 5. Apply the non-negotiable control-plane settings

On self-managed clusters, ensure the API server flags below. (On managed
clusters verify via the provider console / their AOC.)

```text
--anonymous-auth=false
--profiling=false
--audit-log-path=/var/log/kubernetes/audit.log   # see Runbook 7
--encryption-provider-config=/etc/kubernetes/enc.yaml  # see Runbook 3
--tls-min-version=VersionTLS12
```

### 6. Label namespaces for scope

Scope is the foundation of every later control.

```bash
kubectl label ns cde-payments cde-orders pci.scope=cde --overwrite
kubectl label ns default kube-system pci.scope=oos --overwrite
```

## Verification

```bash
# Re-run kube-bench; the FAIL count must match your accepted-exceptions list
kubectl delete job kube-bench -n kube-system
# ...re-apply step 3, then:
jq '[.Controls[].tests[].results[] | select(.status=="FAIL")] | length' kube-bench-$(date +%F).json
```

A passing baseline = `FAIL count == documented-exceptions count`.

## Rollback

Hardening is additive and safe; there is rarely a need to roll back. If a flag
change breaks the API server on a self-managed cluster, restore the previous
static pod manifest from `/etc/kubernetes/manifests/kube-apiserver.yaml.bak`
and the kubelet restarts it automatically.

## Audit evidence

- The dated `kube-bench-YYYY-MM-DD.json` report.
- The accepted-exceptions register (FAILs with compensating controls + sign-off).
- Provider AOC for managed control planes.
- `kubectl get ns --show-labels` proving scope labelling.

## Escalation

- Control-plane unreachable after a flag change → **Platform on-call**, restore backup manifest.
- Provider AOC unavailable or expired → **Compliance lead** (this is a scope blocker).

---
**Next:** [Network Segmentation & CDE Isolation](network-segmentation) — lock the CDE boundary you just labelled.
