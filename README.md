# Homelab: Kubernetes Home Cluster - Applications

[![Build status](https://img.shields.io/github/actions/workflow/status/muhlba91/homelab-home-cluster-applications/pipeline.yml?style=for-the-badge)](https://github.com/muhlba91/homelab-home-cluster-applications/actions/workflows/pipeline.yml)
[![License](https://img.shields.io/github/license/muhlba91/homelab-home-cluster-applications?style=for-the-badge)](LICENSE.md)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/muhlba91/homelab-home-cluster-applications/badge?style=for-the-badge)](https://scorecard.dev/viewer/?uri=github.com/muhlba91/homelab-home-cluster-applications)

This repository contains applications deployed on the `home-cluster` via [Flux](https://fluxcd.io) using [GitOps](https://opengitops.dev).

---

## Requirements

- [mise](https://mise.jdx.dev)

## Bootstrapping

A Kubernetes cluster needs to be bootstrapped with the [Cilium](https://cilium.io) CNI and Flux pointing to this repository.

For Flux to decrypt the initial bootstrap secrets with [SOPS](https://getsops.io) for configuring the [External Secrets Operator](https://external-secrets.io) with [HashiCorp Vault](https://developer.hashicorp.com/vault), a [Google Cloud Service Account](https://cloud.google.com/docs/authentication#service-accounts) with access to the KMS key needs to be set in the `flux-system` namespace.

---

## Directory Structure

The repository is structured in:

- a [`common/`](common/) directory containing shared applications applied across clusters
- a [`sites/`](sites/) directory containing cluster-specific applications

---

## App-of-Apps

The repository follows the app-of-apps pattern for each site.

The first Flux `Kustomization` references the `app-of-apps` directory in the respective site directory.

These bootstrap the main Flux layers under `sites/<site>/<layer>/`:

- `infrastructure`: core cluster infrastructure
- `core`: core applications
- `applications`: user applications running on the cluster or network
- `home-assistant`: [Home Assistant](https://home-assistant.io) related applications

Each layer follows the app-of-apps pattern again using sub-kustomizations defined in the respective application directories.

---

## Common Hosted Services

The `common/` directory contains applications and templates shared across clusters.

### Infrastructure

The following applications are defined in [`common/infrastructure/`](common/infrastructure/).

- [x] [Cert Manager](https://cert-manager.io) - Certificate management using ACME Let's Encrypt.
- [x] Cilium - Provides the cluster CNI and load balancing.
- [x] [External DNS](https://github.com/kubernetes-sigs/external-dns) - Creates DNS records in Google Cloud DNS domains for publicly reachable services.
- [x] External Secrets Operator - Synchronizes secrets from external stores to Kubernetes `Secret` objects.
- [x] [Gateway API](https://gateway-api.sigs.k8s.io) - Installs the Kubernetes Gateway API CRDs.
- [x] [kgateway](https://kgateway.dev) - Exposes Kubernetes Gateway API resources to external and internal clients.
- [x] [Kubelet Serving Cert Approver](https://github.com/alex1989hu/kubelet-serving-cert-approver) - Enables automatic certificate approval by the kubelet.
- [x] [Metrics Server](https://github.com/kubernetes-sigs/metrics-server) - Collects container resource metrics.
- [x] [NVIDIA GPU Operator](https://github.com/NVIDIA/gpu-operator) - Makes the NVIDIA GPU accessible in the cluster.
- [x] [OpenEBS LVM LocalPV](https://github.com/openebs/lvm-localpv) - Provides node-local persistent volumes on the `local-pv` volume group of the infrastructure repository.
- [x] [Reflector](https://github.com/reflector/reflector) - Watches Kubernetes resources and reflects changes to another namespace.
- [x] [Reloader](https://github.com/stakater/Reloader) - Automatically reloads Kubernetes resources when secrets or configmaps change.
- [x] [Rook Ceph](https://rook.io) - Manages persistent storage in the cluster.

### Core Applications

The following applications are defined in [`common/core/`](common/core/).

- [x] AdGuard External DNS ([`common/core/adguard-external-dns/`](common/core/adguard-external-dns/)) - AdGuard DNS integration for External DNS.
- [x] [CloudNativePG](https://cloudnative-pg.io/documentation/current/) - PostgreSQL database operator.
- [x] [Falco](https://falco.org) - Runtime security monitoring for Kubernetes.
- [x] [Gatus](https://gatus.io) - Service status page.
- [x] [KRR](https://github.com/robusta-dev/krr) - Kubernetes Resource Recommendations; runs as a daily CronJob and prints resource optimization suggestions to logs.
- [x] [Kyverno](https://kyverno.io) - Policy engine designed for Kubernetes.
- [x] [Percona Operator for MongoDB](https://docs.percona.com/percona-operator-for-mongodb/) - MongoDB database operator.
- [x] [Trivy Operator](https://aquasecurity.github.io/trivy-operator) - Kubernetes-native security toolkit for continuous vulnerability scanning.
- [x] Monitoring
  - [x] [Victoria Metrics Operator](https://victoriametrics.com) - Victoria Metrics operator for Kubernetes.
  - [x] Victoria Metrics - Victoria Metrics time-series database.
  - [x] [Victoria Logs](https://victoriametrics.com/logs/) - Victoria Metrics log collection and processing.
  - [x] [Vector](https://vector.dev) - Log collection and processing.
  - [x] [Grafana](https://grafana.com) - Visualization of monitoring data.
  - [x] [Prometheus SNMP Exporter](https://github.com/prometheus/snmp_exporter) - Exposes SNMP metrics of network devices.
- [x] [Velero](https://velero.io) - Performs cluster backups.

### (User) Applications

The following applications are defined in [`common/applications/`](common/applications/).

- [x] [Homer](https://github.com/bastienwirtz/homer) - Landing page chart definition, shared across sites and their internal/external exposure variants.
- [x] [InfluxDB](https://www.influxdata.com) - InfluxDB time-series database.
- [x] [Omada Controller](https://www.tp-link.com/us/business-networking/omada-sdn-controller/) - TP-Link Omada Controller.

#### Home Assistant

The following applications are defined in [`common/home-assistant/`](common/home-assistant/).

- [x] Home Assistant - The Home Assistant instance.
  - [x] PostgreSQL instance as the Home Assistant recorder target, configured via the CloudNativePG operator.
- [x] [EMQX](https://www.emqx.io) - A MQTT broker.
- [x] [Telegraf](https://www.influxdata.com/time-series-platform/telegraf/) - Forwards Home Assistant state changes to a local InfluxDB instance.
- [x] [Z-Wave JS](https://github.com/zwave-js/zwave-js-ui) - Full featured Z-Wave Control Panel and MQTT Gateway.

---

## Sites

The `sites/` directory contains cluster-specific applications.

### Vienna (VIE)

The [`sites/vie/`](sites/vie/) site contains the following applications:

#### Infrastructure (VIE)

The following applications are defined in [`sites/vie/infrastructure/`](sites/vie/infrastructure/).

- [x] Cilium
- [x] Kubelet Serving Cert Approver
- [x] Metrics Server
- [x] NVIDIA GPU Operator
- [x] External Secrets
- [x] Cert Manager
- [x] External DNS
- [x] Reloader
- [x] gateway-api
- [x] kgateway
- [x] Rook Ceph
- [x] OpenEBS LVM LocalPV
- [x] Flux Extensions ([`sites/vie/infrastructure/flux-extensions/`](sites/vie/infrastructure/flux-extensions/)) - Provides GitHub alerts and external secrets for Flux.

#### Core Applications (VIE)

The following applications are defined in [`sites/vie/core/`](sites/vie/core/).

- [x] AdGuard External DNS
- [x] CloudNativePG
- [x] KRR
- [x] Monitoring (full stack, see above)
  - [x] Static scrapes ([`sites/vie/core/monitoring/scrapes/`](sites/vie/core/monitoring/scrapes/)) - Victoria Metrics scrapes of devices outside the cluster and of the local volume driver.
    - [x] OpenEBS LVM LocalPV - Volume group and volume metrics.
    - [x] Router (`vie-router-001`)
      - [x] [Node Exporter](https://github.com/prometheus/node_exporter) - System metrics.
      - [x] [Kea Exporter](https://github.com/mweinelt/kea-exporter) - DHCP leases and pools.
      - [x] [FRR Exporter](https://github.com/tynany/frr_exporter) - BGP sessions and routes.
      - [x] [smartctl Exporter](https://github.com/prometheus-community/smartctl_exporter) - Disk health.
      - [x] [CrowdSec](https://www.crowdsec.net) - Metrics.
      - [x] [NUT Exporter](https://github.com/DRuggeri/nut_exporter) - UPS status.
    - [x] MikroTik switches (`vie-switch-001`, `vie-switch-002`) - via the SNMP exporter.
- [x] Kyverno
- [x] Percona Operator for MongoDB
- [x] Falco
- [x] Gatus
- [x] Trivy
- [x] Velero

#### (User) Applications (VIE)

The following applications are defined in [`sites/vie/applications/`](sites/vie/applications/).

- [x] Omada Controller
- [x] InfluxDB
- [x] External Services ([`sites/vie/applications/external-services/`](sites/vie/applications/external-services/)) - Gateway API routes and EndpointSlices for external services on the network.
- [x] [LiteLLM](https://github.com/BerriAI/litellm) - Proxy Server to call 100+ LLM APIs using OpenAI format.
- [x] [Ollama](https://ollama.com) - Local LLM inference server.
- [x] [Immich](https://immich.app) - Photo management solution.
- [x] [LibreChat](https://librechat.ai) - Open-source chat application for AI conversations.
- [x] [Mealie](https://mealie.io) - Recipe management application.
- [x] Homer (internal and external under [`sites/vie/applications/landing-page/`](sites/vie/applications/landing-page/))
- [x] Personal Agents and Assistants
  - [x] MCP Servers
    - [x] [Kubernetes MCP Server](https://github.com/containers/kubernetes-mcp-server) - MCP server to allow personal agents to interact with Kubernetes data.
    - [x] [Victoria Metrics MCP Server](https://github.com/VictoriaMetrics/mcp-victoriametrics) - MCP server to allow personal agents to interact with Victoria Metrics data.
    - [x] [Victoria Logs MCP Server](https://github.com/VictoriaMetrics/mcp-victorialogs) - MCP server to allow personal agents to interact with Victoria Logs data.
  - [ ] Bots

#### Home Assistant (VIE)

The following applications are defined in [`sites/vie/home-assistant/`](sites/vie/home-assistant/).

- [x] EMQX (MQTT Broker)
- [x] Telegraf
- [x] Z-Wave JS
- [x] Home Assistant
- [x] [ecowitt2mqtt](https://github.com/bachya/ecowitt2mqtt) - Forwards data received from ecowitt devices to the MQTT broker.
- [x] [Ring MQTT](https://github.com/tsightler/ring-mqtt) - Amazon Ring devices to MQTT bridge.
- [x] [rethink-cloud](https://github.com/anszom/rethink) - Local cloud replacement for LG ThinQ appliances, bridging them to the MQTT broker.
- [x] [Faster Whisper](https://github.com/SYSTRAN/faster-whisper) - Faster Whisper transcription with CTranslate2.
- [x] [Piper](https://github.com/rhasspy/piper) - A local TTS server.
- [x] [OpenWakeWord](https://github.com/dscripka/openWakeWord) - An open-source audio wake word detection framework.

### Hochschule Burgenland (hochschule-burgenland)

The [`sites/hochschule-burgenland/`](sites/hochschule-burgenland/) site contains the applications used in the Hochschule Burgenland lectures.

#### Infrastructure (hochschule-burgenland)

The following applications are defined in [`sites/hochschule-burgenland/infrastructure/`](sites/hochschule-burgenland/infrastructure/).

- [x] Cilium
- [x] Kubelet Serving Cert Approver
- [x] Metrics Server
- [x] External Secrets
- [x] Cert Manager
- [x] External DNS
- [x] Reloader
- [x] Reflector
- [x] gateway-api
- [x] kgateway
- [x] [Traefik](https://traefik.io) - Exposes Kubernetes `Ingress` resources to external clients.
- [x] Rook Ceph

#### Core Applications (hochschule-burgenland)

The following applications are defined in [`sites/hochschule-burgenland/core/`](sites/hochschule-burgenland/core/).

- [x] CloudNativePG
- [x] Kyverno
- [x] Falco
- [x] Gatus
- [x] Trivy

#### (User) Applications (hochschule-burgenland)

The following applications are defined in [`sites/hochschule-burgenland/applications/`](sites/hochschule-burgenland/applications/).

- [x] [Dex](https://dexidp.io) - OpenID Connect Identity (OIDC) and OAuth 2.0 Provider.
- [x] [ArgoCD](https://argo-cd.readthedocs.io) - GitOps continuous delivery tool for Kubernetes.
- [x] [Harbor](https://goharbor.io) - Container image registry.
- [ ] [Crossplane](https://www.crossplane.io) - Cloud-native control plane.
- [ ] [zot](https://zotregistry.dev) - OCI-native container image registry.

---

## Conventions

### Reconcile Ordering

The `infrastructure`, `core` and `applications` / `home-assistant` layering (`dependsOn` + `wait: true` on the layer Kustomizations) ensures that, on a **new cluster**, storage, networking and base CRDs are available before later layers use them. Within a layer everything reconciles in parallel.

Only add `dependsOn` or `wait: true` where it is strictly required (e.g. `rook-ceph` before `rook-ceph-cluster`, or a CRD-installing operator before its CR extensions). Applications must tolerate a database that comes up later (restart or wait). A failed first bootstrap is fixed by restarting the rollout.

### Application Layout

New apps follow this layout; existing apps keep their names.

```text
common/<layer>/<app>/          # single-component app
  namespace.yaml               # label: kustomize.toolkit.fluxcd.io/prune
  kustomization.yaml           # namespace + extensions/ks + app/ks
  app/                         # ks, kustomization, kustomizeconfig, values,
                               # templates/{repository,release}.yaml
  extensions/                  # ks, kustomization, <kind>-<name>.yaml
  tools/                       # optional: offline helpers, never deployed

common/<layer>/<group>/        # multi-component app, shared namespace
  namespace.yaml
  <component>/app/
  <component>/extensions/

sites/<site>/<layer>/<app>/    # site overlay of a common app
  kustomization.yaml           # common/<layer>/<app>/ + <overlay>/ks.yaml
  <overlay>/ks.yaml            # name: <app>-site, never <app>-extensions
```

---

## Backup and Restore

The current backup and restore strategy consists of:

- CloudNativePG backups for persistent PostgreSQL data
- Percona Backup for MongoDB (PBM) for MongoDB data
- Home Assistant: see next section
- Velero as a second layer disaster recovery for critical workloads

See [`docs/restore.md`](docs/restore.md) for how to restore each of them.

### Home Assistant Backup

Home Assistant related backup and restore is handled via S3 backups.

The following services implement an `initContainer` as well as a nightly `CronJob` to backup data to an S3 bucket. If no data is found in the Persistent Volume yet, the data from S3 will be retrieved and copied over which results in a full restore.

- Ring MQTT

The following services use API calls to determine whether a backup or restore is necessary.

- Home Assistant
- Z-Wave JS UI

The following services also have Git repositories to store their configuration which gets pulled in upon start.

- [Home Assistant](https://github.com/muhlba91/homelab-home-assistant-configuration)
  - Home Assistant also defines its own backup method via a `trigger` and a `shell_command`, and does not rely on a `CronJob`.
- [Ring MQTT](https://github.com/muhlba91/homelab-ring-mqtt-configuration)

---

## Growing a Local Volume

Volumes of the StorageClass `local-pv-lvm` can grow but not shrink, and need free space in the volume group (grow it first, see the infrastructure repository).

- VMSingle: raise the size in the values and merge it.
- VictoriaLogs: the claim templates of a StatefulSet are immutable. Suspend the HelmRelease, patch the size of the claim, delete the StatefulSet with `--cascade=orphan`, merge the new size and resume.

## Scripts

### Validate Manifests

[`scripts/validate-manifests.sh`](scripts/validate-manifests.sh) validates what each site deploys with [flux-schema](https://github.com/fluxcd/flux-schema).

- **Discovery**: starting at `sites/<site>/app-of-apps`, every Flux Kustomization sourced from this repository (`sourceRef.name: cluster-applications`) is followed (`spec.path`) and its path is built and validated, so only deployed paths are checked.
- **Variables**: `cluster-configuration.yaml` and `postBuild.substitute` of each Flux Kustomization are applied, and an undefined variable fails. Kustomizations labeled `substitution.flux.home.arpa/disabled: "true"` skip `cluster-configuration.yaml`.
- **Schemas**: [`scripts/flux-schema.yaml`](scripts/flux-schema.yaml) lists the catalogs (built-in, [ecosystem](https://github.com/controlplaneio-fluxcd/schema-catalog), datree as fallback) and the exceptions. A resource without a schema fails; a new resource needs no change when a catalog has its CRD.
- **Rules**: unknown fields, types and CEL rules (`x-kubernetes-validations`) are checked.

**Prerequisites**: `flux-schema`, `yq` (versions from mise, see [Development](#development))

```bash
./scripts/validate-manifests.sh
```

Exit code is non-zero when any path fails validation.

### Trivy Reports

[`scripts/trivy-reports.py`](scripts/trivy-reports.py) generates a Markdown snapshot of all Trivy Operator reports from the currently active Kubernetes context and writes it to `trivy-reports/trivy-reports-<timestamp>.md`.

The report includes the following sections:

| # | Section | Source CRD |
| --- | --- | --- |
| 1 | **Compliance summary**: pass/fail totals per framework (CIS / NSA / PSS) | `ClusterComplianceReport` |
| 2 | **Failing compliance checks**: every failing control across all frameworks, sorted by failure count | `ClusterComplianceReport` |
| 3 | **Config audit (deduped by check, actionable)**: failing checks aggregated by check ID for non-structural namespaces only, sorted by affected-workload count; includes title and remediation hint | `ConfigAuditReport` |
| 3b | **Config audit (deduped by check, structural)**: same aggregation for `cilium` / `rook-ceph`; compact awareness table with check ID, severity, count and title; no remediation | `ConfigAuditReport` |
| 4 | **Config audit (critical/high actionable findings)**: one row per critical or high finding for non-structural namespaces; includes remediation text and the Trivy detail message | `ConfigAuditReport` |
| 5 | **Config audit (critical/high structural findings)**: same detail view for `cilium` and `rook-ceph`, separated because privileged/hostNetwork access is required by design for a CNI and storage operator | `ConfigAuditReport` |
| 6 | **Unique vulnerability findings**: CVEs deduped across all workloads whose CVSS score meets or exceeds the configured threshold (plus unscored critical/high advisories), with affected-image count and examples | `VulnerabilityReport` |
| 7 | **Exposed secret reports**: workloads with at least one critical or high exposed-secret finding | `ExposedSecretReport` |
| 8 | **RBAC assessment (cluster scoped)**: `ClusterRbacAssessmentReport` summaries sorted by severity | `ClusterRbacAssessmentReport` |
| 9 | **RBAC assessment (namespaced)**: per-namespace RBAC summaries sorted by severity | `RbacAssessmentReport` |
| 10 | **Vulnerability reports by workload**: per-workload/image vulnerability counts (critical through unknown), useful as a long-tail reference | `VulnerabilityReport` |

**Prerequisites**: Python 3, `kubectl` (with a valid context pointing at a cluster running the Trivy Operator)

```bash
# default score threshold (7.0)
./scripts/trivy-reports.py

# custom score threshold
./scripts/trivy-reports.py 8.5
```

### KRR Reports

[`scripts/krr-reports.py`](scripts/krr-reports.py) fetches logs from the last N succeeded KRR CronJob pods, merges their results using the latest current allocations and the maximum recommended values for each container, and generates a Markdown report written to `resource-reports/krr-report-<timestamp>.md`.

For each run, individual pod snapshots are saved as `resource-reports/krr-<timestamp>-pod-N.json` and the merged result as `resource-reports/krr-<timestamp>.json`.

- **Out of range**: containers whose current CPU or memory requests deviate from the KRR recommendation by more than the configured threshold (default: 10 %) or are unset
- **Within range**: containers that are already well-tuned

**Prerequisites**: Python 3, `kubectl` (with a valid context)

```bash
# fetch all available KRR pods and generate report (10 % threshold)
./scripts/krr-reports.py

# use only the last 3 pods
./scripts/krr-reports.py --pods=3

# use a stricter 5 % threshold
./scripts/krr-reports.py --threshold=5

# analyze existing krr-<timestamp>-pod-*.json files without hitting the cluster
./scripts/krr-reports.py --skip-fetch

# combine flags
./scripts/krr-reports.py --pods=5 --threshold=5
```

---

## Continuous Integration and Automations

- [GitHub Actions](https://docs.github.com/en/actions) lint YAML, shell scripts, Python scripts, Markdown, workflows and commits using `yamllint`, `shellcheck`, `ruff`, `rumdl`, `actionlint` and `conform`.
- Security and manifest gates scan secrets (`gitleaks`), review dependencies (`dependency-review`), run OpenSSF Scorecard, and validate manifests with [`scripts/validate-manifests.sh`](#validate-manifests).
- [flate](https://github.com/home-operations/flate) renders each site like Flux would on every pull request and posts the rendered changes against the base branch as a PR comment; the check fails if anything the PR touches does not render.
- [Renovate Bot](https://github.com/renovatebot/renovate) updates Helm charts (`HelmRepository`/`OCIRepository`), container images in `values.yaml` files and Kubernetes manifests, and GitHub Actions.

## Development

Tool versions (`flux-schema`, `yq`, `shellcheck`, `actionlint`, `ruff`, `rumdl`) are managed with mise: run `mise trust` and `mise install` once, then use the validation and lint commands below. `yamllint` and `pre-commit` come from local installs.

```bash
# validate all deployed site manifests
./scripts/validate-manifests.sh

# run repository linters
yamllint .
git ls-files '*.sh' | xargs -r shellcheck
ruff check scripts/
ruff format --check scripts/
rumdl check
actionlint
```

Commits follow Conventional Commits as checked by [`.conform.yaml`](.conform.yaml) and [`.pre-commit-config.yaml`](.pre-commit-config.yaml).
