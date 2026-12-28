# Tik · AI agents

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/agents.md)

Choose a verification package for one role. Read the candidate notice and identify the requested fields. Check the consent state before following a request through to the report and any dispute.

<p align="center"><img src="../figures/ai.svg" alt="Request, assistant and review" width="496"></p>

## Try this request

> Show the verification packages available to my team in Tik. Summarize the stated scope of each package without opening a candidate request.

Open Copilot and check the active account, product and workspace. Choose a record you can inspect yourself. If several records match, identify the intended one before continuing.

![Tik](../../images/assistant-guide.png)

## Compare credential checks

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

The diagram follows the published workflow definition. A free-form model request can choose a different route. Read the inputs and tool order below before starting.

Check the issuer, timestamp and scope on each finding. An unavailable source remains unresolved. A disputed item needs review before it can inform a hiring decision.

Read the scope with the applicant. If consent has expired or a source is unavailable, keep that check unresolved. A delayed response cannot establish that a credential is false.

## Registered workflows

### Check salary data and verification options

`offer_checks` · `resana.hire_copilot` · Tool sequence

**Inputs** `job`

1. `shafaf.get_salary_benchmark`
2. `tik.list_verification_packages`

### Compare credential checks

`tik_packages` · `resana.hire_copilot` · Tool sequence

**Inputs** —

1. `tik.list_verification_packages`

## Access and effects

<p align="center"><img src="../figures/access.svg" alt="Consent, scopes and restrictions" width="496"></p>

The list below describes registered tools. Product installation, consent, delegated scopes and the current role determine what a particular assistant can use. Direct product access and assistant access are checked separately.

`critical` × 12 · `outward` × 12 · `read` × 27 · `write` × 6

For a proposed change, compare the destination, contents, subject and effect with the source. Decline a stale proposal. After approval, open the resulting record in the product. For external actions, check the separate delivery or acceptance receipt.

[Interface and permission inventory](interfaces.md)

## Connect a model in Core

Configure inference on the Core service. Supply the credential through the server's secret manager. Keep it out of the browser, repository, image and logs. Free routes depend on provider capacity and the models currently in its catalogue.

```dotenv
CORE_AI_FREE_MODELS_ONLY=true
CORE_AI_OPENROUTER_DATA_COLLECTION=deny
CORE_AI_TRACE_CONTENT=false
```

For OpenRouter, provide `CORE_AI_OPENROUTER_API_KEY` on the server. Use a synthetic record and inspect the selected route, usage, cost, result and run identifier. A guided workflow may complete entirely through tools. Look for the actual inference receipt to confirm a model call.

## When a run stops

| Symptom | Next check |
| --- | --- |
| Tool unavailable | Check installation, account, scope and consent in that order. |
| Waiting for a decision | Inspect the revision, the eligible reviewer and required votes. |
| Incomplete model response | Keep the original draft. Inspect the finish reason and route capacity. |
| Unknown outcome after retry | Read the run history and target record before submitting another change. |

Inspect consent and request state first. If a check is still pending, compare the checks worker, callback receipt and delivery attempts. Reconcile the original identifier before retrying a paid request.

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md)
