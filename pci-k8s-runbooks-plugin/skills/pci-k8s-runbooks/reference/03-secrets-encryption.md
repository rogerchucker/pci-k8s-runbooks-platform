---
title: Secrets, Encryption at Rest & in Transit
slug: secrets-encryption
order: 3
category: Data Protection
summary: Encrypt etcd at rest, manage secrets with an external KMS, and enforce TLS everywhere cardholder-adjacent data moves.
pci: ["3.5", "3.6", "3.7", "4.2", "4.2.1"]
---

# Secrets, Encryption at Rest & in Transit

## Purpose & PCI mapping

PCI **Requirement 3** protects stored data and **Requirement 4** protects data
in transit. In a tokenized e-commerce design you should hold *no PAN*, but you
still hold high-value secrets (provider API keys, DB credentials, JWT signing
keys) whose compromise would breach the CDE. Treat them with PAN-grade care.

| PCI Req | What it asks | Mechanism |
|---------|--------------|-----------|
| 3.5 | Stored secrets are rendered unreadable | etcd encryption-at-rest + external KMS |
| 3.6 / 3.7 | Key management procedures & rotation | KMS-backed keys, documented rotation |
| 4.2.1 | Strong cryptography in transit | TLS 1.2+ mesh / ingress, cert automation |

> **Native Kubernetes Secrets are base64, not encryption.** Anyone with `get
> secret` or etcd access reads them in clear unless you enable encryption-at-rest.
> Step 1 is mandatory for a CDE cluster.

## Prerequisites

- `cluster-admin` (for self-managed encryption config) **or** managed-provider
  KMS integration enabled.
- An external KMS (cloud KMS, HashiCorp Vault) — avoid local AES keys for the CDE.
- `cert-manager` installed for TLS automation (step 4).

## Procedure

### 1. Enable etcd encryption-at-rest with a KMS provider

Self-managed control plane (`--encryption-provider-config`):

```yaml
apiVersion: apiserver.config.k8s.io/v1
kind: EncryptionConfiguration
resources:
  - resources: ["secrets"]
    providers:
      - kms:
          apiVersion: v2
          name: cde-kms
          endpoint: unix:///var/run/kmsplugin/socket.sock
      - identity: {}   # read-fallback only; never first
```

> Managed clusters: enable the provider's "encrypt secrets with KMS" option
> (e.g. DOKS/EKS envelope encryption) and capture the console screenshot as evidence.

### 2. Re-encrypt existing secrets

Encryption only applies on write. Force a rewrite of every existing secret:

```bash
kubectl get secrets -A -o json | kubectl replace -f -
```

### 3. Stop committing secrets — use an external store

Do **not** keep plaintext Secret manifests in git. Use the **External Secrets
Operator** to sync from Vault/cloud KMS, so git holds only references.

```yaml
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: payments-provider-key
  namespace: cde-payments
spec:
  refreshInterval: 1h
  secretStoreRef: { name: vault-cde, kind: ClusterSecretStore }
  target: { name: provider-key }
  data:
    - secretKey: api_key
      remoteRef: { key: cde/payments, property: provider_api_key }
```

### 4. TLS in transit — automate certificates with cert-manager

```yaml
apiVersion: cert-manager.io/v1
kind: Certificate
metadata:
  name: payments-tls
  namespace: cde-payments
spec:
  secretName: payments-tls
  duration: 2160h      # 90d
  renewBefore: 360h    # 15d
  issuerRef: { name: cde-ca, kind: ClusterIssuer }
  dnsNames: ["payments.cde-payments.svc"]
  privateKey: { algorithm: ECDSA, size: 256 }
```

Enforce TLS 1.2+ at the ingress and reject weak ciphers (PCI 4.2.1 explicitly
disallows early TLS/SSL).

### 5. Restrict who can read secrets

`get secret` is effectively "read the key." Lock it down via RBAC — see
[Runbook 4](rbac-least-privilege). No human should have standing `get secret`
in a CDE namespace; use break-glass.

### 6. Rotation procedure (run quarterly + on suspected compromise)

```bash
# Rotate the provider key in Vault, then force a resync:
kubectl annotate externalsecret payments-provider-key -n cde-payments \
  force-sync="$(date +%s)" --overwrite
kubectl rollout restart deploy/payments -n cde-payments
```

## Verification

```bash
# Confirm a secret is encrypted in etcd (self-managed): the value must NOT be
# readable plaintext. On managed clusters, rely on the provider attestation.
kubectl get secret provider-key -n cde-payments -o jsonpath='{.metadata.name}'

# Confirm TLS version on the edge:
echo | openssl s_client -connect shop.example.com:443 -tls1_1 2>&1 | grep -q "no protocols available" \
  && echo "TLS1.1 correctly rejected"
```

## Rollback ⚠️

- **Never** disable encryption-at-rest on a CDE cluster — that is a compliance
  regression. If a KMS outage blocks the API server, fail over to the KMS HA
  replica; do not switch the first provider to `identity`.
- A bad cert rollout: `kubectl rollout undo deploy/payments -n cde-payments`.

## Audit evidence

- EncryptionConfiguration (self-managed) or provider KMS screenshot.
- KMS key rotation log / policy document (3.6, 3.7).
- cert-manager `Certificate` objects showing 90-day rotation.
- Cipher/TLS-version scan (e.g. `testssl.sh`) of the public edge.

## Escalation

- KMS unreachable → **Platform on-call** (API server may degrade) + **Security**.
- Suspected key compromise → **Incident Response** ([Runbook 10](incident-response)), rotate immediately.

---
**Next:** [Identity, RBAC & Least Privilege](rbac-least-privilege).
