# REGAL website

Public website source for **https://regal.umd.edu**, maintained independently of the research applications.

> **Setup status:** source and deployment tooling are prepared. Automatic production deployment remains disabled. The incoming administrator should start with [HANDOFF.md](HANDOFF.md), then complete [initial setup](ops/README.md). Until then, a successful validation run does **not** mean the live website has changed.

## Edit a page on GitHub

1. Open the file below in this repository.
2. Click the pencil (**Edit this file**).
3. Change the text, then click **Commit changes** and commit to `main`.
4. Open **Actions → Publish website** and check the run for that commit.

After initial setup, a successful deployment publishes the change at https://regal.umd.edu. No AWS login, server connection, Git installation, or local build is needed.

| File | Content |
| --- | --- |
| `index.html` | Home page and news |
| `projects.html` | Research projects |
| `publications.html` | Publications |
| `team.html` | Lab members |
| `collaborate.html` | Collaboration/contact page |
| `lab.css` | Shared appearance |
| `media.json` | Links to large videos stored in GitHub Releases |

Keep filenames and links consistent. New HTML pages can be added at the top level or in `pages/`. Add their links to the navigation on the other pages. Keep the existing five pages and `lab.css`; validation requires them.

## Upload or replace a file

Use **Add file → Upload files**, select or drag the files, and commit to `main`. Upload into the same directory and use the same filename to replace an existing file. Small images can go in `images/` or `assets/`; update the corresponding HTML link if the filename changes.

Only public website files are deployed. The deployment excludes README files, scripts, workflows, server configuration, and all research applications. Do not upload credentials, private keys, research data, or application files.

GitHub browser uploads are limited to **25 MiB per file**. Larger videos use the following browser-only process; Git LFS is not needed.

## Upload a large video through GitHub

1. Open **Releases → Draft a new release**.
2. Choose a new tag starting with `media-`, for example `media-2026-12-20`, targeting `main`.
3. Attach the replacement video and publish the release. Use a simple filename, such as `EVEintro.web.mp4`.
4. Copy the uploaded asset's download link.
5. Edit `media.json` on GitHub. Replace the URL for the video you are updating, leaving its left-hand website path unchanged.
6. Commit to `main` and check **Actions → Publish website**.

Example:

```json
{
  "video/EVEintro.web.mp4": "https://github.com/regalumd/homepage/releases/download/media-2026-12-20/EVEintro.web.mp4"
}
```

Keep the other entries in `media.json` unless you also intend to change them. The deployment downloads the linked video and serves it at the existing `regal.umd.edu/video/...` address. Publishing a media release alone does not change the website. Use a fresh media tag for each replacement; do not replace assets underneath an existing tag. Keep media releases referenced by current or older source commits.

The website package currently allows up to 200 MiB per file and 600 MiB total. Contact the infrastructure administrator before exceeding these limits. A small video can also be uploaded into `video/` through GitHub, provided its path is removed from `media.json` to avoid two sources for the same file.

## Preview before publishing

For review, commit to a new branch and open a pull request. **Validate website** checks the website without production credentials. Merge to `main` when ready.

Optional local preview with Python 3.11 or later:

```bash
python3 scripts/site.py --release site-0000000000000000000000000000000000000000-0-1
python3 -m http.server 8000 --directory dist/site
```

Open http://localhost:8000. This includes videos downloaded from `media.json`. The preview does not run research applications. No extra Python packages are required. Public PR preview hosting is not configured.

## Check publication

Open **Actions → Publish website → the run for your commit**.

- **Prepare** tests and packages the website. It creates a `site-...` release containing the exact deployment artifact.
- **Deploy** activates that release, checks the public website, and confirms success.
- The summary records the release identifier. Save it if you want to return to that version.
- A skipped deployment with **Production deployment is not enabled** means initial administrator setup is incomplete; the live website has not changed.

## Manually redeploy or roll back

Open **Actions → Publish website → Run workflow**, keeping the branch set to `main`.

| Operation | What to enter |
| --- | --- |
| `publish` | Leave the release field empty; validate and deploy the current `main`. |
| `redeploy` | Paste the full `site-...` tag from a previous successful run. This restores the saved artifact without rebuilding old source. |
| `rollback` | Leave the release field empty; restore the previous successful release retained on the server. |

Check that the workflow finishes successfully. Rolling back production does not change source files on `main`: correct or revert the problematic source before the next automatic deployment, or it will be published again. If no previous release exists yet, rollback reports that clearly.

The server keeps five recent successful releases, including the current one. Older releases can be redeployed from GitHub while their `site-...` release assets remain available. Do not edit or delete deployment assets used for rollback.

## Common errors

| Message / symptom | What to do |
| --- | --- |
| `missing local file` | Fix a filename/link or upload the referenced file. |
| `Missing required files` | Restore the named HTML page or `lab.css`. |
| Invalid media entry / HTTP 404 while building | Check the `media.json` asset link and ensure the media release is published. |
| Unsupported website file / size limit | Use supported static file types and documented sizes; ask the administrator if a new type or limit is needed. |
| Tests fail after changing scripts/workflows | Revert or request review of deployment tooling changes. Content editors normally do not need to edit these files. |
| `Production deployment is not enabled` | Initial administrator setup has not been completed. |
| OIDC/AccessDenied, missing role/instance, SSM offline | Administrator must check AWS/GitHub configuration. Do not add personal AWS keys. |
| Another deployment is waiting for confirmation | Wait for the current run; if interrupted, allow approximately 11 minutes for automatic recovery, then retry. |
| Public verification fails | Read the deployment log. Automatic rollback is attempted; verify the site before retrying. |
| Disk space / nginx / certificate / server unreachable | Infrastructure administrator intervention is required. |

Failed builds and incomplete downloads never replace the current site. Activation uses a complete versioned directory and an atomic symlink. If a run disappears before confirmation, a server timer restores the previous site after ten minutes, plus up to seventy seconds for the timer. Host outages still require an administrator.

## Responsibilities and remaining dependencies

Website maintainers handle public content, file uploads, Actions results, manual deployment, and rollback. Review changes to scripts and workflows carefully; HTML/JavaScript shares the same browser origin as the research applications.

The infrastructure administrator owns EC2 availability, nginx, HTTPS/Certbot renewal, disk capacity, the SSM agent, IAM/OIDC, the fixed deployment helper, recovery timer, and GitHub environment restrictions. Helper updates require administrator installation; website deployments cannot update the helper, nginx, or research files.

This repository does not require access to research repositories, databases, or authentication credentials. Existing research routes and their application deployments remain separate. Detailed one-time setup, verification, and recovery are in [ops/README.md](ops/README.md).
