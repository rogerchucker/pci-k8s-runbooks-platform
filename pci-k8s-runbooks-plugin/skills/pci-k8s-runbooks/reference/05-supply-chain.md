---
title: Image Supply Chain & Vulnerability Management
slug: supply-chain
order: 5
category: Software Integrity
summary: Scan, sign, and admission-gate container images; track and remediate vulnerabilities on a PCI clock.
pci: ["6.2", "6.3", "6.3.1", "6.3.3", "11.3.1", "6.4.3"]
---

# Image Supply Chain & Vulnerability Management

## Purpose & PCI mapping

PCI **Requirement 6** demands secure development and timely patching;
**Requirement 11.3** demands vulnerability scanning. For containers this maps to
image scanning, signing/provenance, and an admission gate that refuses anything
unscanned, unsigned, or critically vulnerable.

| PCI Req | What it asks | Mechanism |
|---------|--------------|-----------|
| 6.3.1 | Track & rank vulnerabilities | Registry + cluster scanning (Trivy) |
| 6.3.3 | Patch critical vulns within a defined window | Remediation SLA below |
| 11.3.1 | Internal vulnerability scans | Scheduled cluster image scans |
| 6.4.3 | Only authorized, integrity-verified code runs | Cosign signing + admission policy |

> **The PCI clock.** 6.3.3 requires that *critical* vulnerabilities be patched
> promptly per your risk ranking. Define the SLA (below) and *measure* it — an
> unenforced SLA is the same as none.

### Remediation SLA (document and enforce)

| Severity | CVSS | Patch within |
|----------|------|--------------|
| Critical | 9.0–10 | 7 days (CDE), 14 days (OOS) |
| High | 7.0–8.9 | 30 days |
| Medium | 4.0–6.9 | 90 days |

## Prerequisites

- A private registry (DOCR/ECR/Harbor) — no `:latest`, no public-only pulls into CDE.
- `trivy`, `cosign`.
- A policy controller: **Kyverno** (used below) or OPA Gatekeeper.

## Procedure

### 1. Scan in CI before the image is ever pushed

```bash
trivy image --severity HIGH,CRITICAL --exit-code 1 \
  --ignore-unfixed registry.example.com/shop/payments:1.4.2
# exit-code 1 fails the pipeline on fixable HIGH/CRITICAL
```

### 2. Sign images and generate provenance (SLSA)

```bash
cosign sign --key awskms://... registry.example.com/shop/payments:1.4.2
cosign attest --predicate sbom.spdx.json --type spdxjson \
  --key awskms://... registry.example.com/shop/payments:1.4.2
```

### 3. Admission gate: reject unsigned / disallowed images in the CDE

```yaml
apiVersion: kyverno.io/v1
kind: ClusterPolicy
metadata:
  name: cde-image-trust
spec:
  validationFailureAction: Enforce
  rules:
    - name: only-signed-from-trusted-registry
      match:
        any:
          - resources:
              kinds: [Pod]
              namespaceSelector:
                matchLabels: { pci.scope: cde }
      verifyImages:
        - imageReferences: ["registry.example.com/shop/*"]
          attestors:
            - entries: [{ keys: { kms: "awskms://..." } }]
    - name: block-untrusted-registries
      match:
        any: [{ resources: { kinds: [Pod] } }]
      validate:
        message: "CDE images must come from registry.example.com"
        pattern:
          spec:
            containers:
              - image: "registry.example.com/*"
```

### 4. Pin digests, never tags, in the CDE

```yaml
# Bad:  image: shop/payments:1.4.2
# Good: image: registry.example.com/shop/payments@sha256:9b2c...
```

### 5. Continuous in-cluster scanning

Deploy **Trivy Operator** to continuously scan running workloads and surface
`VulnerabilityReports` as CRDs you can alert on.

```bash
kubectl get vulnerabilityreports -A \
  -o custom-columns=NS:.metadata.namespace,IMG:.report.artifact.repository,CRIT:.report.summary.criticalCount \
  | awk '$3>0'
```

### 6. Remediate on the SLA clock

For each CDE critical: rebuild on a patched base, re-scan, re-sign, roll out,
and record the close date against the SLA. See [Runbook 8](patch-change-management).

## Verification

```bash
# Unsigned image must be REJECTED in a CDE namespace:
kubectl run rogue --image=docker.io/library/nginx -n cde-payments   # expect admission denial

# Confirm zero past-SLA criticals in the CDE:
kubectl get vulnerabilityreports -n cde-payments -o json \
  | jq '[.items[].report.summary.criticalCount] | add'   # track against SLA dates
```

## Rollback

- A too-strict admission policy blocking legitimate deploys: switch
  `validationFailureAction: Audit` *temporarily*, fix the policy, switch back to
  `Enforce`. ⚠️ Do not leave a CDE policy in Audit — that disables the gate.

## Audit evidence

- CI scan logs + the failing-build policy (6.3.1).
- Cosign verification output / public key reference (6.4.3).
- Vulnerability register with open/closed dates vs. SLA (6.3.3, 11.3.1).
- Kyverno policy report (`kubectl get policyreport -A`).

## Escalation

- Critical CVE with no fix available → **Security** for compensating controls + risk acceptance.
- Admission gate down (Kyverno unavailable) → **Platform on-call**; a down gate means unverified images can run — treat as P1.

---
**Next:** [Pod Security & Workload Hardening](pod-security).
