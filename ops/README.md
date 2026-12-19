# Administrator setup and operations

Start with [the handoff checklist](../HANDOFF.md) for completed work, remaining responsibilities, and acceptance status.

## Current status

The public source, media manifest, validation, packaging, GitHub workflows, restricted server helper, and recovery tests are prepared. **Production cutover has not been performed.** The existing website remains in its original directory.

AWS setup remains blocked by `iam:CreateRole` and `ssm:CreateDocument` denials for the current instance role. GitHub access has been resolved: the owner account created the `production` environment, restricted it to the `main` branch, registered the verified instance ID, and explicitly set `WEBSITE_DEPLOY_ENABLED=false`.

An AWS administrator must complete AWS setup; the remaining host setup and GitHub role ARN/enablement steps follow after that. Do not enable production until all prerequisites and the initial cutover checks pass. Never give website maintainers the server's existing instance role or general SSH access.

## Verified architecture

- The public DNS address points directly to the existing EC2 instance in `us-east-2`.
- nginx serves the domain using `/etc/nginx/conf.d/evelyn.conf`, with server-level root `/var/www/regal`.
- Website pages, videos, Unity assets, and other application directories currently share that directory.
- Explicit research routes include `/eve/`, `/evelyn`, `/cityflow/`, `/demo/`, `/conversation_lab/`, `/eve_wiki/`, and `/api/evelyn/agent/` plus staging compatibility routes. Research upstream ports include 8000, 8016, and 8017.
- The website uses plain HTML/CSS with a small inline projects-page script; it needs no application runtime.
- nginx uses the existing Let's Encrypt certificate. Certbot renews using its nginx plugin. DNS, certificate paths, and renewal settings must remain unchanged.
- SSM agent is running, but managed-node online status and its IAM policies still need administrator verification.
- SSH is restricted to existing source addresses. No inbound network rule changes are needed for the proposed SSM path.

Confirm the current instance ID, account, routing, and available disk space again before installation. Do not publish research infrastructure credentials or data in this repository.

## 1. Protect GitHub production access

The `production` environment has already been created in **Settings → Environments**, with deployment branches restricted to the **main branch only**, and no tags allowed. Verify these settings before enabling deployment; do not recreate the environment. Reviewer approval on every content deployment is optional; branch restriction is required by this design.

Review branch protection/rulesets and workflow ownership. If lab members must commit directly to `main`, choose protections that preserve that workflow; do not silently require pull requests for all content edits. Changes to workflow files and deployment scripts need review by the responsible infrastructure maintainer.

Read the repository's actual OIDC subject configuration:

```bash
gh api repos/regalumd/homepage/actions/oidc/customization/sub
```

This repository currently uses **immutable subject identifiers**. Do not copy the older `repo:regalumd/homepage:environment:production` example from generic documentation. Pass the exact returned `sub_claim_prefix` to the policy generator below, then verify the role trust matches it. The environment branch restriction supplies the main-only restriction because environment-scoped default OIDC subjects do not also contain the branch.

## 2. Configure narrowly scoped AWS access

First inspect the existing GitHub OIDC provider and EC2 instance role. Reuse the account's provider if present. If absent, create an IAM OIDC provider for `https://token.actions.githubusercontent.com` with audience `sts.amazonaws.com`.

Confirm that the intended EC2 instance is an online SSM managed node and that its agent supports `ENV_VAR` parameter interpolation (SSM Agent 3.3.2746.0 or later). The document fails closed if those variables are unavailable. If managed-node permissions need adjustment, add only the required Systems Manager permissions to the existing instance role after review; preserve its existing responsibilities.

Generate policies into an administrator-only working directory, using the verified account and instance values:

```bash
python3 ops/render_policies.py \
  --account ACCOUNT_ID \
  --instance INSTANCE_ID \
  --subject-prefix 'EXACT_SUB_CLAIM_PREFIX_FROM_GITHUB' \
  --output /tmp/regal-website-policies
```

Review the output, then create the role and its inline policy:

```bash
aws iam create-role \
  --role-name RegalWebsiteGitHubDeploy \
  --assume-role-policy-document file:///tmp/regal-website-policies/trust.json \
  --max-session-duration 3600
aws iam put-role-policy \
  --role-name RegalWebsiteGitHubDeploy \
  --policy-name WebsiteDeploymentOnly \
  --policy-document file:///tmp/regal-website-policies/permissions.json
aws ssm create-document --region us-east-2 \
  --name RegalWebsiteDeploy --document-type Command --document-format JSON \
  --content file://ops/ssm-document.json
```

If any resource already exists, inspect it before making changes; do not overwrite an unrelated role/document. Keep document version 1 administrator-controlled. The workflow cannot create or edit documents, start sessions, call arbitrary shell documents, or modify IAM/EC2 resources.

The role permits `SendCommand` only for that document and the selected instance. `GetCommandInvocation` requires `Resource: "*"` because it does not support resource-level scoping. The role can poll a known command ID, but cannot list command history. Review that AWS limitation with the account administrator; do not expand it to general SSM read access. Website helper output contains only deployment status.

No static AWS keys, server SSH key, S3 bucket, CloudFront distribution, load balancer, self-hosted GitHub runner, or paid preview service is required.

## 3. Install a reviewed initial release on the host

Choose a validated `site-...` GitHub release produced by **Publish website → Prepare**, and download `site.tar.gz` and `site.sha256`. Verify the checksum. The archive contains only public website files and the release manifest. Use a reviewed checkout of these administrator scripts, not scripts from the artifact.

```bash
sha256sum --check site.sha256
sudo python3 ops/install_host.py \
  --archive /absolute/path/site.tar.gz \
  --checksum THE_SHA256_FROM_SITE_SHA256 \
  --release THE_SITE_RELEASE_TAG
```

The installer validates the archive, creates the non-login `regal-deploy` identity, seeds `/var/www/regal-website/releases/`, installs root-owned helper files under `/usr/local/lib/regal-website`, and enables a one-minute recovery timer. It does **not** change nginx, research services, SSH, or AWS settings. It refuses to overwrite an existing deployment directory or identity; investigate partial installations before retrying.

The helper accepts only a small set of actions and strictly formatted identifiers/checksums. It downloads a fixed filename from this repository's `site-...` GitHub Releases, rejects links/traversal/unexpected files, verifies all content, and can write only the website identity's directory. It never executes uploaded files and cannot edit its own root-owned code.

Confirm that `regal-deploy` has no supplementary research groups, sudo rights, SSH keys, or writable access to research directories. Retain existing permissions on all research files.

## 4. Review and apply the nginx cutover

Back up the active nginx configuration outside the public document root. Record website hashes, route responses, and service start times/PIDs.

Review `ops/nginx-website.conf` and add it **inside the existing HTTPS server block**, leaving the server-level root and every research location unchanged. If a `location /` or the named fallback already exists, reconcile deliberately; never insert a duplicate location.

The new general website location uses `/var/www/regal-website/current`. More specific existing research locations retain their roots, proxies, headers, and WebSocket behavior. A named fallback preserves previously served paths not present in the new website, including existing archives. Website packaging reserves all known research prefixes. New research prefixes must also be reserved in the helper before their rollout.

The existing domain, certificate directives, HTTP redirect, and Certbot configuration stay in place. Run `sudo nginx -t`, then perform one graceful `sudo systemctl reload nginx`. Do not restart research services. Verify the website and all existing research routes immediately. If verification fails, restore the saved nginx file, test it, and reload again. The original `/var/www/regal` website files remain intact for this rollback.

Because the legacy fallback preserves old public paths, deleting a migrated source file is not a way to remove any original copy still served by that fallback. Have an administrator review deliberate retirement of old public URLs separately.

## 5. Enable and prove automatic deployment

Set repository Actions variables:

| Variable | Value |
| --- | --- |
| `WEBSITE_INSTANCE_ID` | Verified EC2 instance ID |
| `WEBSITE_ROLE_ARN` | ARN of `RegalWebsiteGitHubDeploy` |
| `WEBSITE_DEPLOY_ENABLED` | `true`, only after all previous steps pass |

No secrets are required. The workflow uses the `production` environment and short-lived OIDC credentials. Test a manual `publish`, a harmless content commit, a manual `redeploy`, and `rollback`. Confirm both Actions output and the public site. Until the end-to-end tests pass, automatic deployment is not accepted as operational.

## Verification checklist

- All five pages, stylesheet, local references, videos/range requests, homepage URL, and release marker work over HTTPS.
- HTTP redirects and existing certificate details are unchanged.
- `/eve/`, `/evelyn`, `/cityflow/`, `/demo/`, `/conversation_lab/`, `/eve_wiki/`, retired routes, and legacy static paths retain their expected behavior. A HEAD request to the wiki currently returns 405; do not mistake that alone for a failed service.
- Unity asset MIME types and compression headers remain correct.
- An authorized tester verifies research login, authenticated API flows, and WebSocket connections without writing research data unnecessarily. Unauthenticated HEAD requests alone do not prove those flows.
- Research services are not restarted by content deployments; their files and routing configurations are unchanged.
- Failed build, invalid checksum/archive, interrupted activation, overlapping deployments, disk-space failure, and a stale rollback request preserve the working version. Tests cover these in isolated directories; the administrator should also exercise the full SSM path.
- The website identity cannot write research files or change the helper/nginx configuration.
- Confirm the recovery timer operates following an interrupted deployment and after reboot.

## Failure recovery and ongoing ownership

Deployment writes durable intent before switching the symlink. A successful public verification is followed by a separate confirmation. A failed verification requests a compare-and-swap rollback. If the runner vanishes, the timer rolls back an expired pending transaction after ten minutes plus up to seventy seconds. The timer and SSM helper share an exclusive lock; a host outage postpones recovery until the host resumes.

`sudo -u regal-deploy python3 -I /usr/local/lib/regal-website/deploy.py status` reports current state. `recover` processes an expired pending deployment; it does not forcibly roll back a still-live transaction. Check `journalctl -u regal-website-recover.service` for recovery failures. If the helper/timer itself is broken, an administrator can restore the saved original nginx configuration as described above.

Five recent successful releases are retained, with current and previous versions protected. Incomplete staging directories older than twenty minutes are cleaned when the helper/timer runs. Downloads and packages are bounded; installation checks for staging space plus a 1 GiB reserve. Monitor disk usage because research services share the underlying volume. Repeated video revisions increase GitHub media history and local deployment traffic; use fresh media releases and deliberate retention rather than deleting referenced assets.

Review and reinstall helper updates manually; an ordinary website push intentionally cannot replace trusted deployment code. The administrator also owns IAM/OIDC and environment restrictions, nginx, the EC2/SSM lifecycle, HTTPS renewal, storage capacity, and incident recovery. Website maintainers own only public content and the documented GitHub deployment operations.

The website and research applications remain on one browser origin and one EC2 host. Filesystem isolation does not provide browser-origin isolation or independent host availability. Review website JavaScript accordingly.
