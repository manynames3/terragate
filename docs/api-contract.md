# API Contract

Base URL: `http://localhost:8000`

Auth:

- Local `AUTH_MODE=dev`: optional development headers. Refused in private production.
- `PUBLIC_DEMO_MODE=true`: send a random 16-byte secret as 32 lowercase hex characters in `X-TerraGate-Demo-Session`. The web client generates this once per tab session. Keep it out of logs and URLs. Missing or invalid keys return 401. Other sessions cannot access the run by ID. Optional `X-TerraGate-Demo-Actor` selects simulated `reviewer` (default) or `approver` within that session. Ordinary dev headers are ignored.
- `AUTH_MODE=cognito`: user-scoped API routes require a Cognito bearer token and active membership. Health, readiness and sample catalog are public. GitHub webhooks require a signature.

Local dev auth headers:

- `X-TerraGate-User-Email`: optional actor email.
- `X-TerraGate-User-Name`: optional actor display name.
- `X-TerraGate-Role`: optional role. Defaults to `platform-admin`; use `reviewer` for approval flows and `viewer` to verify restricted actions.
- Legacy `X-CloudOps-*` headers are still accepted for older local scripts.

Cognito authorization requires issuer/signature/expiry/client validation and an active database membership for the exact signed `sub` and organization claim. The membership role overrides token groups and `custom:role`. Missing membership returns 403. `COGNITO_APP_CLIENT_ID` is mandatory. The browser prefers ID tokens containing organization attributes; access tokens require the same organization claim and matching client. Private production deployments reject dev authentication. See [operator provisioning](enterprise-workspace.md#migration-and-private-auth-setup).

All responses include `X-Request-ID` (exposed to browser clients). Unexpected errors return a sanitized message and `trace_id`; no raw plan or credential values are included in these error logs.

## Workspace Endpoints

- `GET /api/v1/reviews`: scoped paginated review details. Filters: `q` (repository/PR/finding/resource), `status`, `environment`, `repository` (`owner/name`), `severity`; `limit` 1-100 (default 25), nonnegative `offset`. Returns `items`, filtered `total`, `limit`, `offset`. Status `attention` includes unfinished/comment-pending reviews and high/critical or uncertain findings, even after comment approval; `all` skips status filtering.
- `GET /api/v1/repositories`: repository context observed in scoped saved reviews. This is not registration or proof of installation. `connection=observed_only`, `merge_enforcement=not_verified`.
- `GET /api/v1/audit-log`: run-scoped events with total and pagination (default 50, max 100). Global policy/operator membership events are intentionally excluded.
- `GET /api/v1/runs/{id}/plan`: saved redacted resource changes (`before`, `after`, `after_unknown`, actions), artifact SHA-256 and total. Optional exact `resource` filter, pagination default 25/max 100. Missing artifact: 409; expired file: 410; integrity mismatch: 409. Never returns raw plan data.
- `GET /api/v1/exceptions`: scoped exceptions, optional `run_id` and `finding_id`, default limit 50/max 100, offset. Includes finding title/resource, derived pending/approved/denied/revoked/expired/stale status and attribution.
- `POST /api/v1/runs/{id}/exceptions`: reviewer/admin only. Body: `finding_id`, exact `review_snapshot_hash`, justification (20-2000 nonblank characters), timezone-bearing `expires_at` within 90 days. Assessed run and saved policy required. Duplicate current request/approval or stale snapshot: 409.
- `POST /api/v1/exceptions/{id}/decision`: a **different** platform admin only. Body: `decision` (`approved`, `denied`, `revoked`), notes (10-2000 nonblank characters). Stale/expired/ineligible transition: 409. Approval/denial requires pending; revocation requires approved. No deployment/comment authorization or GitHub check update occurs.
- `GET /health`: process liveness. `GET /ready`: database reachability, returns 503 on failure; not proof of worker/storage/GitHub health.

Run/list/report risk scores are nullable. Unfinished runs are `not_assessed`, failed runs `unavailable`; a completed assessed safe plan can legitimately score zero. Run details include assessment state, saved policy content hash, reviewed commit, local `policy_decision`, blocking/accepted counts and unverified merge enforcement. New deterministic findings include `rule_version` (implementation source hash); historical/LLM findings may have no value. Exceptions do not lower raw scores or change approval status.

## GET /api/v1/auth/me

Returns the current authenticated actor:

```json
{
  "id": "user-123",
  "email": "reviewer@example.com",
  "name": "Review Lead",
  "role": "reviewer",
  "org_id": "acme",
  "groups": ["terragate-reviewers"],
  "auth_provider": "cognito"
}
```

## GET /api/v1/runtime-capabilities

Returns non-secret capability state for the active deployment. The UI uses this response instead of hard-coded integration status. It reports whether GitHub writes are live, mocked, or unavailable; whether sandbox execution and Infracost are active; the auth and execution modes; optional AI/tracing state; and any public-demo upload limit. The endpoint never returns tokens, connection strings, private keys, or credential values.

This endpoint requires a user session. `uploads_enabled` and `max_upload_bytes` describe the upload path. An unknown policy pack, unsupported environment or incomplete PR tuple returns 422 during review creation.

## POST /api/v1/terraform-reviews

Multipart form upload. Requires `reviewer` or `platform-admin`.

Fields:

- `file`: Terraform plan JSON. Required for `execution_mode=uploaded_plan`.
- `environment`: `dev`, `staging`, or `prod`.
- `cloud_provider`: `aws`, `azure`, `gcp`, or `unknown`.
- `repo_owner`: optional.
- `repo_name`: optional.
- `pull_number`: optional.
- `policy_profile`: `default`, `restricted`, or another named profile.
- `execution_mode`: `uploaded_plan` or `sandbox_plan`.
- `terraform_working_dir`: relative path under `TERRAFORM_SANDBOX_ROOT` when `execution_mode=sandbox_plan`.
- `terraform_workspace`: optional Terraform workspace for sandbox execution.
- `terraform_env_vars_json`: optional JSON object of scoped `TF_*`, `AWS_*`, `ARM_*`, `AZURE_*`, `GOOGLE_*`, or `CLOUDSDK_*` env vars.
- `terraform_backend_enabled`: optional boolean.
- `terraform_backend_config_json`: optional JSON object used as `-backend-config` values when backend is enabled.
- `terraform_var_file`: optional var file path under the Terraform working directory.

Response:

```json
{
  "run_id": "run_xxx",
  "status": "queued"
}
```

## POST /api/v1/terraform-reviews/json

JSON upload path for browser-hosted/public-demo deployments where API Gateway/Lambda multipart handling is less predictable. Requires `reviewer` or `platform-admin`. The web UI reads the selected plan file client-side and sends the same file contents through this endpoint.

Request:

```json
{
  "file_name": "tfplan.json",
  "plan_json_text": "{\"format_version\":\"1.2\",\"resource_changes\":[]}",
  "environment": "prod",
  "cloud_provider": "aws",
  "policy_profile": "default",
  "repo_owner": "example",
  "repo_name": "infra",
  "pull_number": 42
}
```

Response:

```json
{
  "run_id": "run_xxx",
  "status": "queued"
}
```

## GET /api/v1/demo/sample-plans

Returns bundled sample plans that can be launched without uploading a file. This endpoint is intended for public demo mode.

## POST /api/v1/demo/terraform-reviews

Starts a review from a bundled sample using the normal review pipeline. Requires a demo session or local dev reviewer/admin. Disabled for private Cognito.

Request:

```json
{
  "sample": "risky-security"
}
```

Supported samples:

- `safe`
- `risky-security`
- `risky-cost`
- `destructive-prod`

Response:

```json
{
  "run_id": "run_xxx",
  "status": "queued"
}
```

## GET /api/v1/runs

Returns recent runs with risk and severity counts.

## GET /api/v1/runs/{run_id}

Returns run status, risk score, summary, graph progress, plan summary, cost estimate, blast radius, Terraform execution metadata, repo context, stored GitHub PR context, latest background job, latest GitHub check, suggested patch count, audit count, and timestamps.

## GET /api/v1/policy-packs

Returns configured policy packs loaded from `apps/api/app/policies/policy_packs`.

Policy pack fields include required tags, allowed regions, allowed instance families, max monthly cost delta, public ingress policy, production stateful deletion rules, and minimum production backup retention.

## GET /api/v1/policy-packs/{name}

Returns one policy pack with the same editable fields.

## PUT /api/v1/policy-packs/{name}

Updates an editable policy pack and records an audit event. Requires `platform-admin`.
When `PUBLIC_DEMO_MODE=true`, policy packs are read-only and this endpoint returns HTTP 403.

Editable fields:

- `description`
- `required_tags`
- `allowed_regions`
- `restricted_allowlist`
- `allowed_instance_families`
- `max_monthly_delta`
- `block_public_admin_ingress`
- `require_cost_center`
- `block_production_stateful_deletes`
- `require_deletion_protection_in_prod`
- `min_prod_backup_retention_days`

## POST /api/v1/github/webhook

Accepts GitHub App/webhook events.

Required headers:

- `X-GitHub-Event`
- `X-Hub-Signature-256` when `GITHUB_WEBHOOK_SECRET` is configured.

Supported trigger:

- `pull_request` actions: `opened`, `synchronize`, `reopened`, `ready_for_review`.

The webhook path generates a Terraform plan through the sandbox runner using `GITHUB_WEBHOOK_TERRAFORM_WORKING_DIR`. If that path is not configured, it returns HTTP 202 with `accepted: false` and a clear reason instead of pretending a review ran.

## GET /api/v1/github/pr-context

Query params:

- `repo_owner`
- `repo_name`
- `pull_number`

Fetches live GitHub PR context with `GITHUB_TOKEN` when configured. If the token is missing, returns a structured dev placeholder.

Response:

```json
{
  "available": true,
  "mock": false,
  "message": "Fetched live GitHub PR metadata and changed-file context.",
  "repo_full_name": "example/infra",
  "pull_number": 42,
  "title": "Harden production database",
  "state": "open",
  "author": "octocat",
  "base_ref": "main",
  "head_ref": "feature/rds-hardening",
  "changed_files_count": 3,
  "additions": 120,
  "deletions": 18,
  "terraform_files": [
    {
      "filename": "infra/rds.tf",
      "status": "modified",
      "additions": 40,
      "deletions": 4,
      "changes": 44
    }
  ]
}
```

## GET /api/v1/runs/{run_id}/findings

Returns structured findings:

```json
{
  "id": "fnd_xxx",
  "title": "Public ingress exposes sensitive service",
  "severity": "high",
  "category": "security",
  "resource_address": "aws_security_group.web",
  "change_actions": ["create"],
  "pr_file_path": "infra/security-groups.tf",
  "pr_file_url": "https://github.com/example/infra/blob/abc123/infra/security-groups.tf",
  "pr_patch": "@@ -1,3 +1,12 @@\n+resource \"aws_security_group\" \"web\" { ... }",
  "evidence": [
    {
      "json_path": "$.resource_changes[0].change.after.ingress[0]",
      "observed_value": "...",
      "expected_value": "Restricted CIDR ranges or private access",
      "rule_id": "SEC-SG-001",
      "explanation": "Ingress from 0.0.0.0/0 or ::/0 should not expose administrative or data ports."
    }
  ],
  "recommendation": "Restrict ingress to approved CIDR ranges, a VPN, or SSM Session Manager.",
  "runbook_checklist": [
    "Confirm approved source CIDR or private access path.",
    "Validate emergency access path such as SSM or VPN.",
    "Schedule post-change external exposure scan."
  ]
}
```

## GET /api/v1/runs/{run_id}/report

Returns report markdown, the exact persisted PR comment draft, remediation summary, risk score, `review_snapshot_hash` (SHA-256), `approval_valid`, and `decision_blocker` (null or an actionable reason decisions are unavailable). The hash binds report content, findings/evidence, artifact hashes, policy inputs, environment, and reviewed PR head. Send this hash back when deciding on the displayed draft.

## GET /api/v1/runs/{run_id}/fix-patches

Returns remediation drafts. Currently generated drafts have `kind: "snippet"` and cannot be approved or committed directly. Their `pr_file_path` is null unless a real mapping was saved; the API does not fabricate file paths.

```json
{
  "id": "fix_xxx",
  "run_id": "run_xxx",
  "finding_id": "fnd_xxx",
  "status": "draft",
  "pr_file_path": "infra/security-groups.tf",
  "summary": "Public SSH ingress: Restrict SSH to approved CIDRs.",
  "kind": "snippet",
  "snippet": "cidr_blocks = var.approved_admin_cidrs",
  "diff": "",
  "review_snapshot_hash": "<64-character patch snapshot SHA-256>",
  "created_at": "2026-05-14T18:00:00Z",
  "approved_at": null,
  "commit_url": null,
  "committed_at": null
}
```

## POST /api/v1/runs/{run_id}/fix-patches/{patch_id}/approve

Requires a reviewer or platform-admin role and a JSON body containing the patch's `review_snapshot_hash`. Returns HTTP 409 for generated or legacy snippets. For a real patch, approval binds its exact contents and review provenance; changes invalidate that approval.

## POST /api/v1/runs/{run_id}/fix-patches/{patch_id}/github-commit

Requires `platform-admin`, current review approval, exact patch approval, and `kind: "patch"`. Generated snippets return HTTP 409 even in public-demo mode. No automatic source-verified patch generator is available yet.

The adapter requires an immutable reviewed head, a complete single-file diff, Git and Terraform tooling, matching hunk context, and passing Terraform syntax/format checks. It pins file reads to the reviewed commit and uses a non-force Git ref update to reject concurrent branch changes. Forks, stale heads, incomplete diffs, and validation failures are rejected. Syntax/format checks are not full module/provider validation.

If patch approval is missing, returns HTTP 409.

Response:

```json
{
  "run_id": "run_xxx",
  "patch_id": "fix_xxx",
  "committed": false,
  "mock": true,
  "message": "GITHUB_TOKEN or GitHub App credentials are not configured. Would commit approved patch to example/infra PR #42.",
  "commit_url": null
}
```

## GET /api/v1/runs/{run_id}/audit-log

Returns recent run audit events for queue/start/complete, approval decisions, GitHub check/comment actions, and patch approvals.

## POST /api/v1/runs/{run_id}/approve

Request:

```json
{
  "notes": "Approved after validating findings.",
  "review_snapshot_hash": "<copy the 64-character hash returned by GET report>"
}
```

Approves only a completed review in `approval_pending`, `approved`, or `rejected` state. Returns 409 for changed snapshots, incomplete/failed runs, already posted runs, legacy runs without policy provenance, or live PR heads that changed. Approval records the actor and snapshot hash. Repeating approval of the same version does not add duplicate decisions.

## POST /api/v1/runs/{run_id}/reject

Request:

```json
{
  "notes": "Needs updates before posting.",
  "review_snapshot_hash": "<copy the 64-character hash returned by GET report>"
}
```

Rejects the displayed completed review and revokes approval. A nonempty reason is required. Uses the same snapshot and lifecycle checks as approval.

## POST /api/v1/runs/{run_id}/github-comment

Posts the exact approved persisted draft. Missing/stale approval or a changed/closed live PR returns HTTP 409; upstream posting failures return 502. Completed repeat requests return the previous result without another external write. Per-run row locks serialize decisions/posts on PostgreSQL; this does not guarantee exactly-once delivery after a process crash or ambiguous network failure. Credentials-free and public-demo modes return explicit mock responses.

Response:

```json
{
  "run_id": "run_xxx",
  "posted": false,
  "mock": true,
  "message": "GITHUB_TOKEN or GitHub App credentials are not configured. Would post to example/infra PR #42.",
  "comment_url": null
}
```
