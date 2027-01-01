<p align="center"><img src="apps/web/public/reference/mark.svg" alt="Tik" width="64" height="64"></p>

<h1 align="center">Tik</h1>

<p align="center"><strong>A clear record of what the candidate agreed to</strong></p>

Tik lets hiring teams request specific checks and gives each candidate a chance to review the request, give consent or withdraw it. Reviewers can see which evidence arrived and which results still need clarification.

<p align="center">
<a href="docs/guide/en/features.md"><img src="docs/guide/badges/features.svg" alt="12 Guides" height="28"></a>
<a href="docs/guide/en/interfaces.md#http-operations"><img src="docs/guide/badges/interfaces.svg" alt="107 API" height="28"></a>
<a href="docs/guide/en/agents.md#registered-workflows"><img src="docs/guide/badges/agents.svg" alt="2 Workflows" height="28"></a>
<a href="docs/guide/en/interfaces.md#mcp-tools"><img src="docs/guide/badges/tools.svg" alt="57 MCP tools" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/kubernetes.svg" alt="6 Workloads" height="28"></a>
</p>

<p align="center">
<a href="DEVELOPMENT.md"><img src="docs/guide/badges/python.svg" alt="Python" height="28"></a>
<a href="docs/guide/en/interfaces.md"><img src="docs/guide/badges/fastapi.svg" alt="FastAPI" height="28"></a>
<a href="docs/architecture/system.json"><img src="docs/guide/badges/postgres.svg" alt="PostgreSQL" height="28"></a>
<a href="docs/guide/en/index.md"><img src="docs/guide/badges/web.svg" alt="Next.js" height="28"></a>
</p>

<p align="center">
<a href="docs/guide/en/index.md">Start here</a> · <a href="docs/guide/en/features.md">Features</a> · <a href="docs/guide/en/agents.md">AI agents</a> · <a href="docs/guide/en/deployment.md#deploy-kubernetes">Kubernetes</a> · <a href="docs/guide/en/deployment.md#deploy-infrastructure">OpenTofu &amp; Terraform</a> · <a href="docs/guide/en/interfaces.md">API and MCP</a> · <a href="docs/explore.html">Interactive manual (open from checkout)</a>
</p>

<p align="center">
<a href="docs/guide/en/features.md">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/journey.png">
  <img src="docs/images/journey.gif" alt="Tik workflow. Prepare a verification package → Withdraw consent → Read a verification report" width="100%">
</picture>
</a>
</p>

**1** [Prepare a verification package](docs/guide/en/features.md#topic-check-packages) · **2** [Withdraw consent](docs/guide/en/features.md#topic-manage-consent) · **3** [Read a verification report](docs/guide/en/features.md#topic-read-report)

### Inside Tik

Let candidates see what will be checked before they consent. Identity, degree, work-history and reference checks with the person's consent, and a wallet of verified credentials.

[![Tik home in dark mode](docs/images/resana-dark.png)](docs/guide/en/index.md)

## Start with a real task

### Request one verification with clear consent

Choose a verification package for one role. Read the candidate notice and identify the requested fields. Check the consent state before following a request through to the report and any dispute.

**[Compare three verification packages by checks, price and turnaround time.](docs/guide/en/features.md#topic-check-packages)**

![Compare three verification packages by checks, price and turnaround time.](docs/images/workspace.png)

### Follow the workflow

<p align="center"><img src="docs/guide/figures/guide-check-packages.svg" alt="Prepare a verification package" width="624"></p>

| Step | Guide | How to check your work |
| --- | --- | --- |
| 1 | [Prepare a verification package](docs/guide/en/features.md#topic-check-packages) | Check the evidence requested in the saved package before using it again. |
| 2 | [Withdraw consent](docs/guide/en/features.md#topic-manage-consent) | Confirm the running checks have stopped and the employer can no longer open the report. |
| 3 | [Read a verification report](docs/guide/en/features.md#topic-read-report) | Review the latest version after a dispute and distinguish the evidence from a hiring decision. |

**[Follow up three pending requests by role, check status and deadline.](docs/guide/en/features.md#topic-track-request)**

![Follow up three pending requests by role, check status and deadline.](docs/images/workflow.png)

> [!TIP]
> **The report lists the requested checks and status.** Read the scope with the applicant. If consent has expired or a source is unavailable, keep that check unresolved. A delayed response cannot establish that a credential is false.

The web client requests approval access at sign-in. A person who declines can open the approval in Core. Verification also depends on the applicant’s consent and the selected provider.

**[Prepare a private verification request with the candidate’s details and the role.](docs/guide/en/features.md#topic-create-request)**

![Prepare a private verification request with the candidate’s details and the role.](docs/images/detail.png)

### Know when a check can begin

Each check needs the candidate’s consent. If a request is waiting, look at the delivery channel and deadline before sending a reminder. The timeline separates the invitation from the candidate’s response.

**[Track consent and verification milestones for each requested check.](docs/guide/en/features.md#topic-track-request)**

![Track consent and verification milestones for each requested check.](docs/images/page.png)

## AI agents and human review

<p>
<a href="docs/guide/en/agents.md"><img src="docs/guide/badges/copilot.svg" alt="AI assistant" height="28"></a>
<a href="docs/guide/en/agents.md#access-and-effects"><img src="docs/guide/badges/permissions.svg" alt="Permissions" height="28"></a>
</p>

Open Copilot in the relevant account. Try this request against a record you can inspect.

<p align="center"><img src="docs/guide/figures/ai.svg" alt="Request, assistant and review in Tik" width="624"></p>

> [!NOTE]
> Show the verification packages available to my team in Tik. Summarize the stated scope of each package without opening a candidate request.

Choose **Compare credential checks** in the workflow guide. The registered agent is `resana.hire_copilot`. This sequence uses registered tools. Check the issuer, timestamp and scope on each finding. An unavailable source remains unresolved. A disputed item needs review before it can inform a hiring decision.

<details>
<summary>Trace the agent’s tool calls</summary>

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Tik
    Person->>Run: tik_packages
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: list_verification_packages
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

</details>

> [!IMPORTANT]
> Check the active account and workspace before confirming a proposal. If a tool stops at a permission or approval step, inspect the saved record before retrying.

[![The Tik AI guide and example request](docs/images/assistant-guide.png)](docs/guide/en/agents.md)

> [!CAUTION]
> A discrepancy can belong to a different person or document version. Confirm the source and let the candidate clarify it before acting on the result.

**[Choose the default check package and decide who may read reports.](docs/guide/en/features.md#topic-employer-settings)**

![Choose the default check package and decide who may read reports.](docs/images/context.png)

## System design

Tik records a request, the subject’s consent and the available evidence. A provider must be connected for real checks. A pending result is not a finding. Core can include package availability in an offer review alongside Shafaf. Verification requests and consent records remain in Tik with their own access rules.

[![Tik system architecture, components and data flow](docs/images/system-design.png)](docs/images/system-design.svg)

Open the [architecture explorer](docs/architecture/explore.html) in your checkout. Select a service to follow the request, trace a Copilot review or change replica counts to see how Kubernetes resource requests change.

[Open the vector diagram](docs/images/system-design.svg) · [Diagram source](docs/architecture/system.py) · [Components and data paths](docs/architecture/system.json) · [Rendering instructions](docs/architecture/render.md)

<details>
<summary>Trace an individual request</summary>

```mermaid
flowchart LR
  U["Verification coordinator"] --> W["Check package"]
  W --> P["Tik API"]
  P --> C["Applicant consent"]
  C --> S[("A verification request")]
  U -. "Connected workflow" .-> A["Resana Copilot"]
  A --> G["Core identity and tool policy"]
  G --> P
  A -. "Optional inference" .-> M["Model router"]
  S --> V["Checks"]
```

</details>

**107 documented HTTP operations** · **57 MCP tools** · **2 guided workflows** · **12 feature guides**

Use the [interface inventory](docs/guide/en/interfaces.md) to identify the operation and its product. The [interactive reference](apps/web/public/reference/index.html) includes the exported request and response definitions. A registered tool still needs the relevant user's access and an enabled product.

## Install with Docker

<p>
<a href="docs/guide/en/deployment.md#deploy-docker"><img src="docs/guide/badges/docker.svg" alt="Docker Compose" height="28"></a>
</p>

Run these commands in a checkout of this repository with Docker, Compose v2 and Make available. The panel and candidate portal have separate addresses. Development identity is isolated. Check both sessions and the notice before trying a request. Keep real verification services disabled during the first rehearsal.

```bash
set -eu
make dev
```

Open [the development site](http://localhost:3900). Reserve the published host ports `3900`, `3910`, `5432`, `8900` when running the complete development stack. Use the same Compose project when reading the logs.

```bash
docker compose ps
docker compose logs --tail=60 web portal api checks
```

[Deployment guide](docs/guide/en/deployment.md) · [First workflow](docs/guide/en/features.md) · [Developer setup](DEVELOPMENT.md)

## Kubernetes and Helm

<p>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/helm.svg" alt="Helm" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/kubernetes.svg" alt="Tik Helm chart and 6 workloads" width="624"></p>

The [tik chart](deploy/helm/tik/Chart.yaml) describes 6 application components. Inspect its [values](deploy/helm/tik/values.yaml) and render a preview before selecting an environment.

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

| Chart key | Enabled | Replicas | CPU request | Memory request | Autoscaling |
| --- | --- | --- | --- | --- | --- |
| `components.web` | Yes | 2 | 100m | 192Mi | HPA 2–8 |
| `components.portal` | Yes | 3 | 150m | 192Mi | HPA 3–16 |
| `components.api` | Yes | 3 | 250m | 256Mi | HPA 3–20 |
| `components.checks` | Yes | 2 | 150m | 192Mi | KEDA 2–10 |
| `components.relay` | Yes | 1 | 50m | 160Mi | Off |
| `components.consumer` | Yes | 1 | 100m | 192Mi | KEDA 1–4 |

At the chart minimum, 12 application pods request 1.85 CPU cores and 2,464 MiB of RAM. [Compare replica counts](docs/explore.html?lang=en#kubernetes) in the downloaded guide and export the estimate as JSON.

The table shows requests per replica and the chart’s autoscaling range. A dash means the value is unspecified. KEDA workloads require its operator and event sources.

> [!WARNING]
> Allow capacity for data services, system pods and overlapping replicas during a rollout. Keep cluster credentials and production values out of the checkout.

Inspect consent and request state first. If a check is still pending, compare the checks worker, callback receipt and delivery attempts. Reconcile the original identifier before retrying a paid request.

## Ansible release checks

<p>
<a href="docs/guide/en/deployment.md#deploy-ansible"><img src="docs/guide/badges/ansible.svg" alt="Ansible" height="28"></a>
</p>

Use [the release playbook](deploy/ansible/release.yml) from the product checkout. The initial check leaves the cluster unchanged. Prepare an absolute, private values file for your target environment.

```bash
python3.13 -m venv .release-venv
. .release-venv/bin/activate
python -m pip install ansible==13.8.0
ansible-galaxy collection list kubernetes.core
helm version --short
ansible-playbook -i localhost, deploy/ansible/release.yml --check
```

[Review values, rollout and recovery](docs/guide/en/deployment.md) before enabling an install. Choose a single owner for a release. Check the existing state before switching tools.

## OpenTofu, Terraform and GitOps

<p>
<a href="docs/guide/en/deployment.md#deploy-infrastructure"><img src="docs/guide/badges/tofu.svg" alt="OpenTofu" height="28"></a>
<a href="deploy/cloud/preview/main.tf"><img src="docs/guide/badges/terraform.svg" alt="Terraform" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-vagrant"><img src="docs/guide/badges/vagrant.svg" alt="Vagrant" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-flux"><img src="docs/guide/badges/flux.svg" alt="Flux GitOps" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/infrastructure.svg" alt="OpenTofu, Helm and Terraform" width="624"></p>

Compare a local render of the tik chart with the Helm provider. Install Python 3.10+, Helm 3 and one of the two supported engines. Pick one command and set the preview Kubernetes version to match your target.

```bash
python3 deploy/cloud/run.py preview tofu --kube-version 1.35.0
python3 deploy/cloud/run.py preview terraform --kube-version 1.35.0
```

The sample chart renders **57 Kubernetes objects** without test hooks. Open the [OpenTofu guide](docs/explore.html?lang=en&engine=tofu#infrastructure) or [Terraform guide](docs/explore.html?lang=en&engine=terraform#infrastructure) in the checkout to compare the JSON counts, then review the plan with the release owner.

| Path | What it does |
| --- | --- |
| [OpenTofu and Terraform](deploy/cloud/preview/main.tf) | Compare resources by kind with a provider plan. The preview has no writable release. |
| [Remote state](deploy/cloud/release/main.tf) | Prepare a separate stage, review the Kubernetes namespace and lock state before applying a plan. |
| [Vagrant lab](deploy/cloud/Vagrantfile) | Package the chart at HEAD. Compare both engines in an isolated Ubuntu or Debian guest. |
| [Flux GitOps](deploy/cloud/run.py) | Generate a suspended HelmRelease for a reviewed Git source and a namespace-scoped values Secret. |

### Verify a release from GitHub and GHCR

<p>
<a href="docs/releases.md"><img src="docs/guide/badges/ghcr.svg" alt="GHCR" height="28"></a>
<a href=".github/workflows/release.yml"><img src="docs/guide/badges/signatures.svg" alt="Signatures" height="28"></a>
</p>

[Download the release package](https://github.com/resana-ai/tik/releases) · [Browse GitHub Packages](https://github.com/orgs/resana-ai/packages)

Before rolling out Tik, match the signed container images to the Helm chart and Git commit. The [release guide](docs/releases.md) lists the image paths, checksums and verification commands.

[Follow the release, VM and GitOps instructions](docs/guide/en/deployment.md) · [Explore the interactive guide](docs/explore.html#infrastructure)

## Explore the guides

[![Tik interactive manual in dark mode](docs/images/manual-dark.png)](docs/explore.html)

Open `docs/explore.html` from the checkout in your browser. Select a numbered part of the illustration, search for a feature with **Ctrl+K** and follow its links to the relevant API and agent tools. The Markdown editions work directly in the repository.

[English guides](docs/guide/en/index.md) · [Workflow steps](docs/guide/en/agents.md) · [API inventory](docs/guide/en/interfaces.md)

[Docker Compose](docs/guide/en/deployment.md#deploy-docker) · [Helm](docs/guide/en/deployment.md#deploy-kubernetes) · [Ansible](docs/guide/en/deployment.md#deploy-ansible) · [OpenTofu and Terraform](docs/guide/en/deployment.md#deploy-infrastructure) · [Vagrant](docs/guide/en/deployment.md#deploy-vagrant) · [Flux](docs/guide/en/deployment.md#deploy-flux)
