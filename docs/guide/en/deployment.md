# Tik · Deployment

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · [Interfaces](interfaces.md) · **Deployment** · [فارسی](../fa/deployment.md)

[Docker Compose](deployment.md#deploy-docker) · [Kubernetes and Helm](deployment.md#deploy-kubernetes) · [Ansible](deployment.md#deploy-ansible) · [OpenTofu and Terraform](deployment.md#deploy-infrastructure) · [Vagrant](deployment.md#deploy-vagrant) · [GitOps with Flux](deployment.md#deploy-flux)

<a id="deploy-docker"></a>

## Docker and Compose

<p align="center"><img src="../figures/docker.svg" alt="Docker Compose" width="496"></p>

Start at the product repository root with Docker, Compose v2 and Make. Use an isolated development database. If two products publish the same port, adjust their host mappings and update the sign-in callback to match the new origin before connecting them.

The panel and candidate portal have separate addresses. Development identity is isolated. Check both sessions and the notice before trying a request. Keep real verification services disabled during the first rehearsal.

**Published host ports** `3900`, `3910`, `5432`, `8900`

```bash
set -eu
make dev
```

Open [http://localhost:3900](http://localhost:3900). Once the services start, use another shell in the same project to inspect state and recent logs. Apply the same environment and port overrides in that shell.

```bash
docker compose config --services
docker compose ps
docker compose logs --tail=60 web portal api checks
```

### Verify a complete path

Choose a verification package for one role. Read the candidate notice and identify the requested fields. Check the consent state before following a request through to the report and any dispute.

Check the issuer, timestamp and scope on each finding. An unavailable source remains unresolved. A disputed item needs review before it can inform a hiring decision.

Inspect consent and request state first. If a check is still pending, compare the checks worker, callback receipt and delivery attempts. Reconcile the original identifier before retrying a paid request.

Stop this development project while retaining its volumes.

```bash
docker compose stop
```

## Connect the installation

Check the issuer, public origin and registered browser callback in Core. Resolve the public address from the browser and the internal service URL from the workload. Exercise sign-in and service authorization independently. Keep service secrets in the environment’s secret store and outside browser builds or exported manuals.

Core can include package availability in an offer review alongside Shafaf. Verification requests and consent records remain in Tik with their own access rules.

<a id="deploy-kubernetes"></a>

## Kubernetes and Helm

<p align="center"><img src="../figures/kubernetes.svg" alt="Kubernetes and Helm" width="496"></p>

[Chart.yaml](../../../deploy/helm/tik/Chart.yaml) · [values.yaml](../../../deploy/helm/tik/values.yaml) · [release.yml](../../../deploy/ansible/release.yml)

Render the chart against the repository defaults or its CI fixture. The preview is private because a rendered template may contain environment data. This step makes no cluster changes.

```bash
set -eu
umask 077
chart=deploy/helm/tik
helm dependency build "$chart" --skip-refresh
helm lint "$chart"
preview=$(mktemp)
helm template tik "$chart" --namespace resana > "$preview"
grep '^kind:' "$preview" | sort | uniq -c
printf 'Review %s locally\n' "$preview"
```

Inspect the preview file and remove it with `rm -- "$preview"` in that shell when done. Prepare a separate values file for the target environment.

### Workloads in this chart

| Chart key | Enabled | Replicas | CPU request | Memory request | Autoscaling |
| --- | --- | --- | --- | --- | --- |
| `components.web` | Yes | 2 | 100m | 192Mi | HPA 2–8 |
| `components.portal` | Yes | 3 | 150m | 192Mi | HPA 3–16 |
| `components.api` | Yes | 3 | 250m | 256Mi | HPA 3–20 |
| `components.checks` | Yes | 2 | 150m | 192Mi | KEDA 2–10 |
| `components.relay` | Yes | 1 | 50m | 160Mi | Off |
| `components.consumer` | Yes | 1 | 100m | 192Mi | KEDA 1–4 |

Each scaling range shows the configured minimum and maximum. Check the metric source for HPA and the operator and event source for KEDA. Count only enabled workloads in the baseline.

Requests apply to one replica. A dash indicates a missing value at that chart key. For a baseline, multiply each enabled component’s request by its replica count. Account separately for data services, shared infrastructure, migration jobs and overlapping replicas during rollout.

### Estimate application requests

| Scenario | Pods | CPU (millicores) | Memory (MiB) |
| --- | --- | --- | --- |
| One pod per enabled workload | 6 | 800 | 1184 |
| Chart minimum | 12 | 1850 | 2464 |
| Chart maximum | 59 | 10150 | 12576 |

Open **Plan application capacity** in the [interactive guide](../../explore.html?lang=en#kubernetes). Choose a scenario and download the JSON estimate. Compare it with your values file. Fixed workloads keep their configured replica count in both the minimum and maximum.

**Values sections** `image`, `host`, `gateway`, `cronJobs`, `migrations`, `config`, `secrets`, `postgres`, `networkPolicy`

### Prepare the target

1. Pin the component images. Record the database revision and verify a restore before migrations.
2. Confirm the namespace, hostname, TLS certificate, registry access and secret references.
3. Set `CONTEXT` to the intended kubeconfig context, `NAMESPACE` to the existing namespace and `VALUES` to an absolute path outside version control.

```bash
test -n "$CONTEXT" && test -n "$NAMESPACE" && test -f "$VALUES" || exit 1
kubectl --context "$CONTEXT" get namespace "$NAMESPACE"
helm lint deploy/helm/tik -f "$VALUES"
```

### Option A · Install or upgrade with Helm

This command changes the selected cluster. Run it after a review of the rendered values, the migration order and the recovery plan.

```bash
set -eu
chart=deploy/helm/tik
helm dependency build "$chart" --skip-refresh
test -n "$CONTEXT" && test -n "$NAMESPACE" && test -f "$VALUES" || exit 1
helm lint "$chart" -f "$VALUES"
helm upgrade --install tik "$chart" \
  --kube-context "$CONTEXT" --namespace "$NAMESPACE" \
  -f "$VALUES" --atomic --wait --timeout 15m
```

<a id="deploy-ansible"></a>

## Option B · Manage the release with Ansible

<p align="center"><img src="../figures/ansible.svg" alt="Ansible" width="496"></p>

Ansible manages the same chart. Use Python 3.13 in a fresh virtual environment. Check mode stages a private chart copy, prepares local dependencies and validates the render.

```bash
python3.13 -m venv .release-venv
. .release-venv/bin/activate
python -m pip install ansible==13.8.0
ansible-galaxy collection list kubernetes.core
helm version --short
ansible-playbook -i localhost, deploy/ansible/release.yml --check
```

Repeat check mode with the reviewed environment file. Compare the proposed components with the current release.

```bash
ansible-playbook -i localhost, deploy/ansible/release.yml --check \
  -e resana_values="$VALUES"
```

The next step opts into a real release using `resana_apply=true`. Use one release path for this revision.

```bash
test -n "$CONTEXT" && test -n "$NAMESPACE" && test -f "$VALUES" && \
ansible-playbook -i localhost, deploy/ansible/release.yml \
  -e resana_context="$CONTEXT" \
  -e resana_namespace="$NAMESPACE" \
  -e resana_values="$VALUES" -e resana_apply=true
```

<a id="deploy-infrastructure"></a>

## Option C · OpenTofu or Terraform

<p align="center"><img src="../figures/infrastructure.svg" alt="OpenTofu and Terraform" width="496"></p>

[Interactive walkthrough](../../explore.html?lang=en#infrastructure) · [Preview root](../../../deploy/cloud/preview/main.tf) · [Release root](../../../deploy/cloud/release/main.tf)

Install Python 3.10 or later, Helm 3 and either engine in the 1.x series from 1.10 onward. Run a preview from the repository root. It compares Helm with a read-only plan by resource kind, excluding test hooks. Supply the Kubernetes version you are targeting. First initialization needs access to the provider registry or a configured mirror. Both provider locks pin version 3.3.0.

**Enabled by default** `web`, `portal`, `api`, `checks`, `relay`, `consumer`

```bash
python3 deploy/cloud/run.py preview tofu --kube-version 1.35.0
python3 deploy/cloud/run.py preview terraform --kube-version 1.35.0
```

### Compare your result with the guide

With the sample values and Kubernetes `1.35.0`, the `tik` chart renders 57 objects. Each preview prints one JSON line. Paste only that line in the guide to compare counts in your browser. Keep values files, credentials and the actual plan out of the form. Different settings can change these counts. A match says nothing about workload health.

[Compare with OpenTofu](../../explore.html?lang=en&engine=tofu#infrastructure) · [Compare with Terraform](../../explore.html?lang=en&engine=terraform#infrastructure)

| Kubernetes kind | Objects |
| --- | --- |
| `Cluster` | 1 |
| `ConfigMap` | 2 |
| `CronJob` | 11 |
| `Deployment` | 6 |
| `ExternalSecret` | 2 |
| `HTTPRoute` | 2 |
| `HorizontalPodAutoscaler` | 3 |
| `Job` | 1 |
| `NetworkPolicy` | 8 |
| `PodDisruptionBudget` | 6 |
| `Pooler` | 1 |
| `PrometheusRule` | 1 |
| `PrometheusServiceLevel` | 3 |
| `ScaledObject` | 2 |
| `ScheduledBackup` | 1 |
| `Service` | 4 |
| `ServiceAccount` | 1 |
| `ServiceMonitor` | 2 |

If counts differ, compare chart revisions, workload switches and the target Kubernetes version. Use `--include-crds --skip-tests` when comparing with Helm. If initialization fails, check registry access or your provider mirror before touching the lock file. Identify the current release owner and the state backup before making changes.

### Choose the target and store state

Choose one owner for this release. Plan an explicit migration with a state backup before switching engines or taking over a release managed by Helm, Ansible or Flux. Keep the same backend and default workspace across revisions. The name of the Helm release is `tik`.

| Input | Choose before staging |
| --- | --- |
| `CONTEXT` | Exact context from the selected kubeconfig |
| `KUBE_CONFIG` | Absolute path to a trusted kubeconfig outside this repository |
| `NAMESPACE` | Existing application namespace |
| `STATE_NAMESPACE` | Restricted namespace for state Secrets and locking Leases |
| `VALUES` | Private YAML file with pinned images and references to existing Secrets, outside the checkout |
| `STAGE` | New directory outside the checkout with an existing parent |

Preparation copies the chart and values into a new private stage and validates the configuration with the backend disabled. Review `target.json`, `state.hcl` and `values.yaml` there. The next block contacts the cluster for remote state and planning. Check storage, migration jobs, images and any proposed replacement. Protect the stage and remote state. Both the plan and its text output can contain confidential values.

### OpenTofu

```bash
set -eu
umask 077
test -f "$VALUES" && test -f "$KUBE_CONFIG" || exit 1
test -n "$CONTEXT" && test -n "$NAMESPACE" && test -n "$STATE_NAMESPACE" || exit 1
test "$NAMESPACE" != "$STATE_NAMESPACE" || exit 1
test -n "$STAGE" && test ! -e "$STAGE" || exit 1
python3 deploy/cloud/run.py prepare tofu \
  --namespace "$NAMESPACE" --state-namespace "$STATE_NAMESPACE" \
  --context "$CONTEXT" --kubeconfig "$KUBE_CONFIG" \
  --values "$VALUES" --output "$STAGE" --kube-version 1.35.0
```

**Connect and review the plan**

```bash
set -eu
umask 077
test -f "$STAGE/state.hcl" || exit 1
tofu -chdir="$STAGE" init -backend-config=state.hcl -lockfile=readonly
tofu -chdir="$STAGE" plan -lock-timeout=2m -out=reviewed.tfplan
tofu -chdir="$STAGE" show -no-color reviewed.tfplan
```

**After approval only.** This command executes the saved plan immediately.

```bash
tofu -chdir="$STAGE" apply -lock-timeout=2m reviewed.tfplan
```

### Terraform

```bash
set -eu
umask 077
test -f "$VALUES" && test -f "$KUBE_CONFIG" || exit 1
test -n "$CONTEXT" && test -n "$NAMESPACE" && test -n "$STATE_NAMESPACE" || exit 1
test "$NAMESPACE" != "$STATE_NAMESPACE" || exit 1
test -n "$STAGE" && test ! -e "$STAGE" || exit 1
python3 deploy/cloud/run.py prepare terraform \
  --namespace "$NAMESPACE" --state-namespace "$STATE_NAMESPACE" \
  --context "$CONTEXT" --kubeconfig "$KUBE_CONFIG" \
  --values "$VALUES" --output "$STAGE" --kube-version 1.35.0
```

**Connect and review the plan**

```bash
set -eu
umask 077
test -f "$STAGE/state.hcl" || exit 1
terraform -chdir="$STAGE" init -backend-config=state.hcl -lockfile=readonly
terraform -chdir="$STAGE" plan -lock-timeout=2m -out=reviewed.tfplan
terraform -chdir="$STAGE" show -no-color reviewed.tfplan
```

**After approval only.** This command executes the saved plan immediately.

```bash
terraform -chdir="$STAGE" apply -lock-timeout=2m reviewed.tfplan
```

The release disables automatic adoption, waits for jobs, limits history to ten revisions and uses a 15-minute operation timeout. Helm recovery cannot reverse a database migration. Check the product data separately.

<a id="deploy-vagrant"></a>

## Vagrant lab

<p align="center"><img src="../figures/vagrant.svg" alt="Vagrant" width="496"></p>

[Guest walkthrough](../../explore.html?lang=en#vagrant) · [Vagrantfile](../../../deploy/cloud/Vagrantfile)

Start each block at the repository root with Git, a POSIX shell and Vagrant 2.4. The package uses the committed chart, preview code and provider locks at HEAD. Inspect the archive and commit before boot. The guest gets no shared checkout or host kubeconfig. It checks both renderers without starting the application. Allow network access for the box, tools and provider downloads.

```bash
set -eu
sh deploy/cloud/lab/pack.sh
(cd deploy/cloud && vagrant validate)
```

**Choose one provider.** VirtualBox · Ubuntu 24.04 · 2 vCPU · 2 GiB

```bash
(cd deploy/cloud && vagrant up --provider=virtualbox)
```

For Linux x86-64 with Bash, QEMU and qemu-img, choose the Debian guest. The only forwarded guest port is SSH on host loopback. Export `RESANA_LAB_TCG=1` for slower software emulation if necessary.

```bash
set -eu
vagrant plugin install vagrant-qemu --plugin-version 0.8.0
(cd deploy/cloud && vagrant up --provider=qemu)
```

Check that both inventories identify the same chart and match the inspected workloads. Run the preview again, then halt the guest. After changing commits, repack and run `vagrant up --provision` from `deploy/cloud`.

```bash
(cd deploy/cloud && vagrant ssh -c 'cd ~/.local/share/resana-lab/current && PATH="$HOME/.local/share/resana-lab/bin:$PATH" TF_PLUGIN_CACHE_DIR="$HOME/.local/share/resana-lab/plugins" python3 deploy/cloud/run.py preview tofu')
(cd deploy/cloud && vagrant halt)
```

<a id="deploy-flux"></a>

## Option D · GitOps with Flux

<p align="center"><img src="../figures/flux.svg" alt="GitOps with Flux" width="496"></p>

Use Flux with the v2 HelmRelease API. In the target namespace, prepare a GitRepository named `tik` pointing at this repository, a least-privilege `tik-release` service account and a Secret named `tik-values` with the `values.yaml` key. [Check the handoff](../../explore.html?lang=en#flux).

```bash
set -eu
umask 077
python3 deploy/cloud/run.py flux --namespace "$NAMESPACE" \
  --source tik --service-account tik-release \
  --values-secret tik-values > tik-release.json
```

The generated resource starts suspended. Review the chart path, source revision, namespace and values. Add it to your delivery repository. Activate it with a separate reviewed change to `spec.suspend`. Reconciliation follows Git revisions, even if the chart version has not changed. Compare the source revision and release conditions before replaying an upgrade.

```bash
kubectl --context "$CONTEXT" -n "$NAMESPACE" get gitrepository tik
kubectl --context "$CONTEXT" -n "$NAMESPACE" describe helmrelease tik
kubectl --context "$CONTEXT" -n "$NAMESPACE" get pods,svc,jobs
```

[OpenTofu](https://opentofu.org/docs/language/settings/backends/kubernetes/) · [Terraform](https://developer.hashicorp.com/terraform/language/backend/kubernetes) · [Vagrant](https://developer.hashicorp.com/vagrant/docs/cli/validate) · [Flux](https://fluxcd.io/flux/components/helm/helmreleases/)

## Verify and recover

```bash
test -n "$CONTEXT" && test -n "$NAMESPACE" || exit 1
helm status tik --kube-context "$CONTEXT" -n "$NAMESPACE"
helm history tik --kube-context "$CONTEXT" -n "$NAMESPACE"
kubectl --context "$CONTEXT" -n "$NAMESPACE" get pods,svc,jobs
```

Inspect consent and request state first. If a check is still pending, compare the checks worker, callback receipt and delivery attempts. Reconcile the original identifier before retrying a paid request.

Sign in, read one permitted record and exercise one assistant workflow with synthetic data. If rollout stalls, retain the relevant events and job logs before retrying. Helm rollback leaves database migrations in place. Confirm compatibility with the earlier application before reverting.

[Docker Compose](https://docs.docker.com/compose/) · [Kubernetes resources](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/) · [Helm](https://helm.sh/docs/helm/helm_upgrade/) · [Ansible](https://docs.ansible.com/projects/ansible/latest/collections/kubernetes/core/helm_module.html)

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · [Interfaces](interfaces.md) · **Deployment**
