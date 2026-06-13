# Access-Controlled Skill Delivery for In-Cluster Agents — Design

**Status:** Draft for review · **Date:** 2026-06-13 · **Owner:** Platform/SRE

## 1. Problem & goals

Agents running in the Kubernetes cluster must obtain Skills (e.g.
`pci-k8s-runbooks`) only after **authorization**, where a *requesting* agent and
an *approving* authority are distinct parties. Authorization is managed by the
in-cluster identity provider (`agent-idp`).

**Goals**
- A requesting agent cannot obtain a Skill's content (`SKILL.md` + `reference/`)
  without a valid, current grant.
- "Request" and "approve" are separated; approval is **policy-tiered** (auto for
  read-only skills, approver-agent for guarded skills, human escalation for the
  most sensitive).
- Every request, decision, grant, and delivery is auditable.
- Fail **closed**: any component outage denies new access, never opens it.
- Reuse what's deployed: `agent-idp`, the `permission-model` tiers, `ts-proxy`,
  and the hardening patterns from the PCI runbooks.

**Non-goals**
- Replacing `agent-idp` (we extend it).
- Authorizing agent *actions* in general (this is scoped to **skill delivery**;
  the same primitives generalize later).
- A public/multi-tenant marketplace.

## 2. Building blocks already in the cluster

| Component | Role in this design |
|---|---|
| `agent-idp` (issuer + JWT signing key + admin/internal API + Postgres) | Authorization Server (AS) + Policy Decision Point (PDP) + approval orchestrator |
| `permission-model` (ReadOnly / Write / **GuardedWrite**) | Skill **tier** taxonomy: read-only → auto-grant, guarded → approval-required |
| `agent-idp-ts-proxy` (Tailscale) | Out-of-cluster / human approver identity path |
| Runbook viewer (nginx serving skill content) | Becomes the protected origin behind the Skill Gateway |

## 3. Architecture

```mermaid
flowchart LR
  subgraph req[ns: agent-requester]
    RA[Requesting Agent\nSA: requester]
  end
  subgraph appr[ns: agent-approver]
    AP[Approver Agent\nSA: approver]
  end
  subgraph idp[ns: agent-idp]
    IDP[agent-idp\nAS + PDP + CIBA]
    OPA[(OPA policy)]
    PG[(Postgres:\ngrants/audit)]
  end
  subgraph gw[ns: skill-gateway]
    GW[Skill Gateway / PEP\nbundle API]
    ORIGIN[Skill content store\n SKILL.md + reference/]
  end
  HUMAN[Human approver\nvia ts-proxy / tailnet]
  SIEM[(SIEM / audit log)]

  RA -- 1 bc-authorize --> IDP
  IDP <--> OPA
  IDP <--> PG
  AP -- 3 approve/deny (admin API) --> IDP
  IDP -. 2 pending .-> AP
  AP -. escalate .-> HUMAN
  RA -- 4 poll /token --> IDP
  RA -- 5 GET bundle + Bearer/DPoP --> GW
  GW -- validate (jwks/introspect) --> IDP
  GW --> ORIGIN
  IDP --> SIEM
  GW --> SIEM
```

Roles: **AS/PDP** = `agent-idp`, **PEP** = Skill Gateway, **Resource** = skill
content store. The Skill Gateway is the only component that can read skill
content; the requesting agent never reaches the origin directly.

## 4. Identity model

- Each agent gets its **own Namespace + ServiceAccount** (least privilege;
  `automountServiceAccountToken` set deliberately).
- The agent authenticates to `agent-idp` using a **projected ServiceAccount
  token** with `audience: agent-idp`. The IdP validates it via the Kubernetes
  **TokenReview** API (or by trusting the cluster's OIDC discovery + JWKS).
  → No bootstrap client secret to manage.
- `sub` for authorization = the SA identity
  (`system:serviceaccount:agent-requester:requester`).
- **Optional hardening:** SPIFFE/SPIRE for cryptographic workload identity and
  mTLS between agents ↔ gateway. Start with SA tokens; add SPIRE if the threat
  model demands sender-constrained transport identity.

## 5. Authorization model

A Skill is a protected resource:

```
resource: skill:<id>            e.g. skill:pci-k8s-runbooks
actions:  read | use
scope string: skill:<id>:<action>
```

Each Skill carries a **tier** (operator-set; default = `guarded`):

| Tier | Maps to permission-model | Approval |
|---|---|---|
| `public` | (n/a) | none — open |
| `read-only` | AgentReadOnly | **auto-grant** by OPA |
| `guarded` | **GuardedWrite** | approver agent (policy-tiered) |
| `restricted` | (highest) | guarded **+ human-in-the-loop** via ts-proxy |

## 6. Approval flow (OIDC CIBA, poll mode)

CIBA is the standards-based decoupled-approval pattern (consumer ≠ approver).

1. **Request** — Requesting agent → `POST /bc-authorize` (client auth = its SA
   token as a client assertion):
   ```
   scope=skill:pci-k8s-runbooks:read
   login_hint=system:serviceaccount:agent-requester:requester
   binding_message="runbook lookup for incident #1234"
   reason="answer CDE segmentation question"
   ```
   IdP records a `ciba_request`, calls **OPA** with `{agent, skill, action, ctx}`:
   - `read-only`/`public` skill → **auto-approve** immediately.
   - `guarded`/`restricted` → status `pending`; notify approver.
   Returns `{ auth_req_id, expires_in, interval }`.

2. **Notify** — Approver agent reads `GET /admin/pending-approvals`
   (auth: `ADMIN_API_KEY`) — or receives a push. For `restricted`, it escalates
   to a human over the tailnet (ts-proxy) and waits.

3. **Decide** — Approver → `POST /admin/approvals/{auth_req_id}/approve|deny`
   with a decision reason. Approver SA can *only* decide; it cannot mint tokens.

4. **Poll & mint** — Requesting agent → `POST /token`
   (`grant_type=urn:openid:params:grant-type:ciba`, `auth_req_id`). Returns:
   - `authorization_pending` / `slow_down` while undecided,
   - a short-lived **access token** once approved,
   - `access_denied` / `expired_token` otherwise.

5. **Fetch** — Agent → `GET /skills/pci-k8s-runbooks/bundle` at the Skill
   Gateway with `Authorization: Bearer` (+ `DPoP`). Gateway validates and returns
   the signed bundle.

## 7. Token design

JWT access token (short-lived, never usable against the cluster API):

```jsonc
{
  "iss": "<AGENT_IDP_ISSUER>",
  "sub": "system:serviceaccount:agent-requester:requester",
  "aud": "skill-gateway",                 // audience-bound to the PEP only
  "scope": "skill:pci-k8s-runbooks:read", // skill + action, minimal
  "grant_id": "g_01J…",                   // for revocation / audit join
  "cnf": { "jkt": "<DPoP key thumbprint>" }, // sender-constrained
  "exp": "+10m", "iat": "…", "jti": "…"
}
```

Controls: **TTL ≤ 10–15 min**, **`aud=skill-gateway`**, **scope = one skill+action**,
**DPoP (`cnf.jkt`) sender-constraint** so a stolen bearer token is useless to a
different key holder. Signing key is **KMS-backed and rotated** (PCI Req 3.6/3.7,
Runbook 3).

## 8. Skill-bundle API (the chosen delivery model)

The grant materially provisions the skill — content is fetched at runtime.

```
GET /skills                      -> list skills + tier + current version (coarse, low-sensitivity)
GET /skills/{id}/manifest        -> { skill, version, files:[{path, sha256}] }  (for change detection)
GET /skills/{id}/bundle          -> signed bundle   [Bearer + DPoP required]
```

**Bundle format** (JSON; tar.gz variant also offered):
```jsonc
{
  "skill": "pci-k8s-runbooks",
  "version": "1.0.0",
  "files": [
    { "path": "SKILL.md",                 "sha256": "…", "content_b64": "…" },
    { "path": "reference/02-network-segmentation.md", "sha256": "…", "content_b64": "…" }
  ],
  "issued_at": "…",
  "signature": "<gateway/idp signature over the canonical manifest>"
}
```

**Gateway checks before serving:** valid signature/issuer = `agent-idp`,
`aud=skill-gateway`, scope contains `skill:{id}:read`, not expired, DPoP proof
matches `cnf.jkt`, grant still active (introspection or short-TTL trust).

**Agent side:** verify the bundle signature against the known gateway/IdP public
key, verify each file `sha256`, then write into the agent's skills dir and
`/reload-plugins` (or load via the SDK skill source). Version pinning lets agents
skip re-fetch when unchanged.

## 9. Policy (OPA / Rego sketch)

```rego
package skill.authz
default decision := "deny"

decision := "auto"   if { input.skill.tier == "read-only"; allowed_client }
decision := "auto"   if { input.skill.tier == "public" }
decision := "approve" if { input.skill.tier == "guarded";    allowed_client }
decision := "approve_human" if { input.skill.tier == "restricted"; allowed_client }

allowed_client if { input.agent.sub == data.clients[_] }   // allow-list of agent SAs
```

Tiers + client allow-list are data the operator manages; the policy bundle is
versioned and signed.

## 10. Data model (Postgres, in agent-idp)

```
skills(id PK, tier, current_version, origin_ref, created_at)
ciba_requests(auth_req_id PK, agent_sub, skill_id, action, reason, binding_message,
              status[pending|approved|denied|expired|consumed],
              decided_by, decided_at, created_at, expires_at, interval_s)
grants(grant_id PK, agent_sub, skill_id, action, ciba_request_id FK,
       issued_at, expires_at, revoked_at NULL)
audit_log(id PK, ts, actor, action, target, decision, request_id, grant_id, details_jsonb)
```

`audit_log` is append-only and **shipped off-cluster to the SIEM** (Runbook 7) —
on-cluster rows are a convenience copy, not the system of record.

## 11. Kubernetes deployment

- Namespaces: `agent-requester`, `agent-approver`, `skill-gateway` (+ existing
  `agent-idp`). Each labelled and PSS-`restricted`; gateway/IdP hardened exactly
  like the runbook viewer (non-root, read-only FS, caps dropped, limits, PDB).
- **NetworkPolicy (default-deny + minimal allows):**
  - `agent-requester` → `skill-gateway` (bundle) and `agent-idp` (token) only.
  - `agent-approver` → `agent-idp` admin API only.
  - only `skill-gateway` → skill content origin.
  - `agent-idp` → Postgres, OPA, ts-proxy.
- TLS everywhere (cert-manager, Runbook 3); mTLS gateway↔IdP if SPIRE adopted.

## 12. Audit & PCI mapping

| Concern | Control | PCI / Runbook |
|---|---|---|
| Who requested which skill, when, why | `ciba_requests` + audit_log | 10.2 / RB7 |
| Who approved / denied | `decided_by`, signed decision | 7.2, 10.2 / RB4 |
| Time-boxed access | grant `expires_at`, short token TTL | 8.x / RB4 break-glass |
| Tamper-evident trail | append-only → SIEM | 10.5 / RB7 |
| Least privilege | per-skill scope, SA allow-list | 7.2 / RB4 |

## 13. Threat model (highlights)

| Threat | Mitigation |
|---|---|
| Bearer token theft / replay by another agent | DPoP sender-constraint + short TTL + `aud=skill-gateway` |
| Confused-deputy on the gateway | strict `iss`/`aud`/scope checks; gateway trusts only agent-idp |
| Approver agent compromise | approver can only *decide*, never mint; `restricted` requires human; anomaly alerts |
| Bundle tampering in transit | signed bundle + per-file sha256 + TLS/mTLS |
| Scope escalation | one skill+action per token; no wildcard scopes |
| Request flooding / DoS | rate-limit `/bc-authorize` per SA; request expiry |
| Grant used after revoke | introspection on fetch, or accept ≤TTL window; revoke list |
| Signing-key compromise | KMS-backed key, rotation (RB3) |
| Audit tampering | off-cluster append-only store (RB7) |

## 14. Failure modes (all fail closed)

- **agent-idp down** → no new grants; existing short tokens valid only until exp.
- **OPA down** → guarded/restricted → deny; (auto tier may hold or deny — config).
- **Gateway down** → no skill delivery.
- **Approver down** → guarded requests stay pending until expiry; human escalation.
- **Origin/content store down** → gateway 503; no stale-serve of unauthorized data.

## 15. Implementation roadmap

- **P0 — Registry & tiers:** skill registry + per-skill tier config; classify
  `pci-k8s-runbooks` (start `guarded`); OPA data bundle + client allow-list.
- **P1 — Skill Gateway (PEP):** bundle/manifest API, JWT+DPoP validation, bundle
  signing/verification; NetworkPolicy + restricted PSS; **stub tokens** for dev.
- **P2 — IdP CIBA:** `/bc-authorize`, `/token`, grant store, OPA call, auto-grant
  for read-only; JWKS for the gateway.
- **P3 — Approver agent:** admin API consumption, decision flow, policy-tiered
  guarded approval.
- **P4 — Hardening:** DPoP/mTLS, human-in-the-loop via ts-proxy, SIEM audit,
  revocation, rate limits.
- **P5 — Agent integration:** agent-side fetcher that pulls the bundle on grant,
  verifies, writes to the skills dir, reloads (Claude Code `/reload-plugins` or
  SDK skill source).

## 16. Open questions

1. Is `agent-idp` extensible to add CIBA endpoints, or do we front it with a thin
   AS shim that owns the grant store and delegates signing to it?
2. DPoP vs mTLS for sender-constraint — DPoP is simpler app-side; mTLS pairs with
   SPIRE. Pick one for P1.
3. Bundle signer: gateway key or the IdP signing key? (Prefer IdP key so trust
   roots at one place.)
4. Revocation strictness: introspect-on-every-fetch (strong, chattier) vs.
   short-TTL-only (simpler). Default: short TTL + revoke list checked on fetch.
5. Default tier for a newly registered skill — recommend `guarded` (deny-by-default).

---
*Operate this subsystem by its own runbooks: it inherits Runbooks 2 (segmentation),
3 (secrets/TLS), 4 (RBAC/break-glass), 6 (pod hardening), and 7 (audit).*
