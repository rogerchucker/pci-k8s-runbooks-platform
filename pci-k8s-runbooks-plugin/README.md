# PCI-DSS Kubernetes Runbooks — Claude Code Plugin

A Claude Code **plugin** that ships one Skill: an authoritative, on-demand
reference for operating Kubernetes under **PCI DSS v4.0** for a simple/tokenized
e-commerce platform. When a Claude agent is asked an operational or compliance
question (CDE segmentation, secrets/encryption, RBAC, image supply chain, pod
security, audit logging, patching, backup/DR, incident response, continuous
compliance), the skill routes it to the right runbook and answers with the PCI
requirement and the runbook's exact procedures.

This repo is **both the plugin and its own marketplace** — one repo, one
install.

## Install (for the consuming agent / teammate)

```bash
# 1. Add this repo as a marketplace (GitHub shorthand)
/plugin marketplace add <owner>/<repo>          # e.g. rajarshic/pci-k8s-runbooks-plugin

# 2. Install the plugin from it
/plugin install pci-k8s-runbooks@pci-k8s

# 3. Activate without restarting
/reload-plugins
```

After install the skill auto-triggers on relevant questions, or invoke it
explicitly with `/pci-k8s-runbooks`. Verify with `/plugin list`.

> Local testing before pushing: `/plugin marketplace add ./pci-k8s-runbooks-plugin`.

### Using it from the Claude Agent SDK

The SDK discovers skills from the same filesystem locations. Point the agent's
plugin/skill directory at a checkout of this repo (or install via the plugin
flow), and the `pci-k8s-runbooks` skill becomes available to that agent.

## What's inside

```
.claude-plugin/
  plugin.json          # plugin manifest (name, version, metadata)
  marketplace.json     # marketplace listing (source: "./" = this repo)
skills/
  pci-k8s-runbooks/
    SKILL.md           # routing index + usage instructions
    reference/         # the 12 runbooks (loaded on demand)
```

## Maintaining / updating content

The runbooks here are kept in sync from the canonical source project
(`pci-runbooks/runbooks/`). The source project's `deploy.sh` runs the sync on
every deploy, or do it manually:

```bash
cp /path/to/pci-runbooks/runbooks/*.md skills/pci-k8s-runbooks/reference/
```

Bump `version` in **both** `.claude-plugin/plugin.json` and the entry in
`.claude-plugin/marketplace.json` when you publish changes (semver). Consumers
pull updates with `/plugin marketplace update pci-k8s`.

## Validate before publishing

```bash
claude plugin validate ./ --strict
```

## License

MIT. The runbooks are a strong practical baseline aligned to PCI DSS v4.0 — not
a substitute for a formal QSA assessment of your actual scope.
