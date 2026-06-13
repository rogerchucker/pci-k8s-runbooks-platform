---
title: Identity, RBAC & Least Privilege
slug: rbac-least-privilege
order: 4
category: Access Control
summary: Enforce least-privilege RBAC, SSO-backed human access with MFA, and break-glass procedures for the CDE.
pci: ["7.2", "7.2.1", "8.2", "8.3", "8.4", "8.6"]
---

# Identity, RBAC & Least Privilege

## Purpose & PCI mapping

PCI **Requirement 7** (least privilege) and **Requirement 8** (identify &
authenticate) govern who can touch the cluster. Kubernetes RBAC is the
enforcement layer; your IdP (SSO + MFA) is the identity layer.

| PCI Req | What it asks | Mechanism |
|---------|--------------|-----------|
| 7.2.1 | Access by job function, least privilege | Namespaced Roles, no standing cluster-admin |
| 8.2 | Unique IDs for each user | OIDC SSO — no shared kubeconfigs |
| 8.3 | MFA for all access into the CDE | Enforced at the IdP |
| 8.6 | Service/system accounts managed & limited | Dedicated ServiceAccounts, no `default` SA |

> **No shared credentials.** A shared `cluster-admin` kubeconfig is an instant
> 8.2 failure. Every human authenticates as themselves through OIDC; every
> workload uses its own ServiceAccount.

## Prerequisites

- An OIDC IdP (Okta, Entra ID, Google) with **MFA enforced** on the CDE group.
- API server configured for OIDC (`--oidc-issuer-url`, `--oidc-client-id`) or
  managed-cluster OIDC integration enabled.
- `kubectl` with `cluster-admin` for the initial RBAC setup (then locked away).

## Procedure

### 1. Wire human identity to the IdP (no local users)

Map IdP groups to cluster roles. Example: `cde-operators` group → read + limited
write in CDE namespaces; `cde-admins` → break-glass only.

```bash
kubectl auth whoami   # must show your OIDC identity, not a static token
```

### 2. Define least-privilege Roles per CDE namespace

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: cde-operator
  namespace: cde-payments
rules:
  - apiGroups: ["apps"]
    resources: ["deployments"]
    verbs: ["get", "list", "watch", "patch"]   # restart/scale, not delete
  - apiGroups: [""]
    resources: ["pods", "pods/log"]
    verbs: ["get", "list", "watch"]
  # NOTE: 'secrets' deliberately absent — read via break-glass only
```

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: cde-operators
  namespace: cde-payments
subjects:
  - kind: Group
    name: cde-operators       # from the IdP
    apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: Role
  name: cde-operator
  apiGroup: rbac.authorization.k8s.io
```

### 3. Eliminate standing cluster-admin

```bash
# Audit who has cluster-admin today:
kubectl get clusterrolebindings -o json | jq -r '
  .items[] | select(.roleRef.name=="cluster-admin") |
  .metadata.name as $n | .subjects[]? | "\($n)\t\(.kind)\t\(.name)"'
```

Remove human subjects from `cluster-admin`. Replace with the break-glass flow (step 5).

### 4. Give every workload its own ServiceAccount

The `default` SA must never be used and must not auto-mount a token.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: payments
  namespace: cde-payments
automountServiceAccountToken: false   # opt in only where needed
```

Patch the namespace `default` SA to also stop auto-mounting:

```bash
kubectl patch sa default -n cde-payments -p '{"automountServiceAccountToken":false}'
```

### 5. Break-glass for elevated CDE access ⚠️

Standing admin is forbidden; emergencies use a time-boxed, logged elevation.

```bash
# Break-glass: create a 1-hour binding, alert, and auto-expire.
kubectl create rolebinding breakglass-$(whoami)-$(date +%s) \
  --clusterrole=admin --user="$(kubectl auth whoami -o jsonpath='{.status.userInfo.username}')" \
  -n cde-payments
# Fire an alert to #security, then DELETE the binding the moment you're done.
```

Every break-glass event is an auditable, reviewed record (8.2.4, 10.2.2).

## Verification

```bash
# Prove an operator CANNOT read secrets:
kubectl auth can-i get secrets -n cde-payments --as-group=cde-operators   # -> no
# Prove they CAN restart a deployment:
kubectl auth can-i patch deployments -n cde-payments --as-group=cde-operators # -> yes
# Confirm no human holds cluster-admin:
kubectl get clusterrolebindings -o json | jq '[.items[]|select(.roleRef.name=="cluster-admin").subjects[]?|select(.kind=="User")]|length'  # -> 0
```

## Rollback

RBAC changes are reversible by re-applying the prior Role/Binding manifests from
git. Keep all RBAC in version control so rollback = `kubectl apply -f` the
previous revision.

## Audit evidence

- IdP screenshot showing MFA enforced on the CDE group (8.3).
- `kubectl get roles,rolebindings,clusterrolebindings -A -o yaml` snapshot.
- `kubectl auth can-i --list` output for each role (least-privilege proof).
- Break-glass event log for the assessment period (who, when, why, duration).
- Quarterly access review sign-off (7.2.4).

## Escalation

- Standing cluster-admin discovered on a human → **Security**, revoke now.
- OIDC/IdP outage blocking all access → **Platform on-call**, use break-glass static admin from the sealed vault (logged).

---
**Next:** [Image Supply Chain & Vulnerability Management](supply-chain).
