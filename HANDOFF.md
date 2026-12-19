# REGAL website handoff

**Status as of December 19, 2026: repository setup is complete; production deployment is not activated.**

Repository: https://github.com/regalumd/homepage  
Public website: https://regal.umd.edu  
Production branch: `main`

## Start here

The website source and deployment tooling are ready for an administrator to complete the initial setup. AWS administrative authentication was unavailable, so AWS configuration and the server cutover were not performed. The existing live website and research services were left unchanged.

**Editing this repository does not yet update the live website.** `WEBSITE_DEPLOY_ENABLED` is explicitly `false`. A green preparation/validation run is not evidence of a successful production deployment.

## Completed work

| Item | Status |
| --- | --- |
| Independent repository | Existing `regalumd/homepage` initialized; visibility remains public |
| Website source | Five HTML pages and `lab.css` copied byte-for-byte from the live website into the repository root |
| Existing videos | All three public videos uploaded to the `media-initial` release; uploaded checksums match the originals |
| Browser-only maintenance instructions | [README.md](README.md): edit pages, upload/replace files, and update larger videos through Releases |
| Validation and packaging | GitHub Actions workflow tested successfully; 13 deployment safety tests passed |
| Deployment and recovery code | Prepared for atomic releases, manual redeploy, rollback, and recovery after interrupted deployments |
| GitHub production environment | Created and restricted to the `main` branch only |
| Repository variables | Verified server ID registered; production enablement set to `false` |
| Routing rehearsal | Separate localhost nginx test preserved the checked website/research route responses; no production nginx change |

Validation evidence: [successful preparation run](https://github.com/regalumd/homepage/actions/runs/50505773200). Its production deployment job was intentionally skipped.

## Who needs to finish setup

The recipient needs either all three forms of access below or cooperation from the relevant administrators:

1. **AWS administrator access**, including completion of the account's required MFA, to manage the OIDC provider, deployment IAM role/policy, and SSM document, and inspect managed-node connectivity.
2. **GitHub repository administrator access** to verify production restrictions and configure the remaining Actions variable.
3. **Server SSH and sudo access** to install the reviewed helper and perform the limited nginx cutover.

An SSH PEM key grants server access; it does not grant AWS IAM permissions. Do not use the existing EC2 instance role as the GitHub deployment role. Do not request or exchange passwords, MFA codes, or private keys in this repository.

## Remaining work, in order

Follow [ops/README.md](ops/README.md) for commands and technical details. The following is the completion checklist, not a claim that these changes have already been made.

- [ ] **Authenticate as an authorized AWS administrator.** Use AWS CloudShell from an authenticated console session, or a separately named administrator CLI profile. The inspected server's AWS CLI is `/home/ubuntu/bin/aws`; a normal SSH shell may not include it in `PATH`. For remote browser authentication, it supports `/home/ubuntu/bin/aws login --remote --profile regal-admin --region us-east-2`. Complete MFA normally and verify the account with `sts get-caller-identity`. When using this profile, add `--profile regal-admin` to every AWS setup command in the operations guide; otherwise commands may fall back to the insufficient EC2 instance role.
- [ ] **Confirm the intended EC2 instance in `us-east-2`.** Its ID is recorded in GitHub's `WEBSITE_INSTANCE_ID` Actions variable. Confirm it still serves `regal.umd.edu` and is online in Systems Manager. Inspect the instance role/agent and make only any necessary SSM adjustments.
- [ ] **Configure GitHub OIDC and the restricted deployment role.** Reuse an existing matching OIDC provider if present. Generate and review policies using `ops/render_policies.py`, then create `RegalWebsiteGitHubDeploy`. The repository uses immutable OIDC subject identifiers; read the actual subject prefix as described in the operations guide. Do not substitute a generic repository-name-only trust example.
- [ ] **Create the restricted `RegalWebsiteDeploy` SSM document** from `ops/ssm-document.json`. The workflow uses version 1. Inspect any existing resource before creating or modifying it.
- [ ] **Download a validated website release and install the host helper.** Use a `site-...` release associated with a successful preparation run. Download `site.tar.gz` and `site.sha256`, verify the checksum, and follow the `ops/install_host.py` instructions. The helper and recovery timer are not currently installed by this work.
- [ ] **Back up and review nginx, then perform the cutover.** Add the reviewed website locations inside the existing HTTPS server block. Preserve its server-level root and all research locations. Test nginx before a graceful reload. Keep the original website files available for cutover rollback. No DNS or certificate replacement is needed.
- [ ] **Verify the initial cutover.** Check public pages, videos, redirects, HTTPS, application assets, authentication/API flows, and WebSocket connections. Review the full checklist in the operations guide. Restore the saved nginx configuration if cutover verification fails.
- [ ] **Set `WEBSITE_ROLE_ARN`** in repository Actions variables to the restricted role's ARN. Recheck the existing `production` environment's main-only branch restriction.
- [ ] **Set `WEBSITE_DEPLOY_ENABLED=true` only after the previous steps pass.** Run **Actions → Publish website → Run workflow → publish**. Confirm that the deployment job actually runs and public verification succeeds.
- [ ] **Complete acceptance tests.** Demonstrate a harmless website commit automatically deploying, a manual redeploy, rollback to a known good release, and recovery from an interrupted/unconfirmed deployment. Verify research services remain operational. Record the successful run links and update this document and the README status notice only after these tests pass.

The first prepared deployment release is:

`site-1f4a45d0f074b7b48ce92a8b0145a59577008f25-50505773200-1`

Use a newer successfully validated release if website content has changed since that run. Preparation releases are not necessarily releases that have previously run in production.

## Maintenance after activation

Website maintainers can edit files directly on GitHub or use **Add file → Upload files**, then commit to `main`. Larger videos use a fresh `media-*` GitHub Release followed by a `media.json` update. Routine publishing, deployment status, redeployment, and rollback are handled through GitHub; see [README.md](README.md).

The infrastructure administrator remains responsible for AWS/IAM/SSM access, EC2 availability, disk space, nginx, certificate renewal, the installed helper and recovery timer, and incidents that cannot be resolved through GitHub. Website maintenance does not require access to research repositories or research data.

## Acceptance record

| Evidence | Result |
| --- | --- |
| Source preparation and validation | Passed; linked above |
| AWS OIDC/SSM end-to-end deployment | Not yet tested |
| Production host installation and cutover | Not yet performed |
| Automatic website update from a commit | Not yet tested |
| Production manual redeploy and rollback | Not yet tested |
| Authenticated research flows/WebSockets after cutover | Not yet tested |

The recipient should replace the pending entries with dated run links and verification results when initial setup is complete.
