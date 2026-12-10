# Releasing CodeLens

Releases are published by `.github/workflows/release.yml` when a tag like `v0.3.0` is pushed. Never upload from a local machine.

The workflow uses **PyPI Trusted Publishing**: PyPI accepts uploads only from this repository's release workflow, proven by a short-lived token that GitHub issues for each run. No PyPI password or API token is stored anywhere.

## One-time setup

The PyPI project is `codelens-terminal`; the command it installs is `codelens`. TestPyPI is not used: the check before publishing happens through an approval pause instead (step 3 below), on the exact files that will be uploaded.

**1. Create an account.** Create an account on [PyPI](https://pypi.org/account/register/) and turn on two-factor authentication (required).

**2. Add a pending publisher.** Go to *Your account → Publishing → Add a new pending publisher → GitHub* and enter:

| Field | Value |
|---|---|
| PyPI project name | `codelens-terminal` |
| Owner | `shiv-am0` |
| Repository name | `CodeLens` |
| Workflow name | `release.yml` |
| Environment name | `pypi` |

A pending publisher does **not** reserve the name; only the first successful upload does.

**3. Create the GitHub environment.** In *GitHub → Settings → Environments*, create `pypi`.
- Add yourself under **Required reviewers**. Every release then pauses before uploading until you approve it.
- Under **Deployment branches and tags**, allow only tags matching `v*`.

## Each release

1. **Prepare a pull request.** On a branch:
   - set `version` in `pyproject.toml`;
   - move the changelog entries under a new `## [x.y.z] - YYYY-MM-DD` heading in `CHANGELOG.md`, with today's date;
   - add the version's link at the bottom of `CHANGELOG.md`.

   Merge once CI is green. CI's `package` job already builds the wheel and sdist and installs each outside the checkout.
2. **Tag the merge commit on `main`.** The tag must equal the version, or the workflow stops:
   ```bash
   git switch main && git pull
   git tag -a v0.3.0 -m "CodeLens 0.3.0"
   git push origin v0.3.0
   ```
3. **Try the exact files before approving.** The workflow builds the wheel and sdist, checks them, installs each outside the checkout, then pauses at the `pypi` environment. Download what it built and try it in a clean shell:
   ```bash
   gh run list --repo shiv-am0/CodeLens --workflow release.yml --limit 1   # note the waiting run's ID
   gh run download RUN_ID --repo shiv-am0/CodeLens --name dist --dir /tmp/codelens-dist
   pipx install /tmp/codelens-dist/codelens_terminal-0.3.0-py3-none-any.whl
   codelens --version && codelens doctor
   pipx uninstall codelens-terminal
   ```
4. **Approve the deployment.** Approve it on the workflow run page. The workflow uploads to PyPI, then creates a GitHub Release with the changelog section and the built files. If anything looked wrong, reject instead: nothing has been uploaded yet.
5. **Verify from PyPI.** Run `pipx install codelens-terminal`, then `codelens --version`, then a quick `codelens open . && codelens analyze SESSION --section overview` with your model.

**Pre-releases.** Tags such as `v0.4.0rc1`, `v0.4.0b1` or `v0.4.0a1` publish to PyPI as pre-releases, and the GitHub Release is marked as a pre-release. `pip` and `pipx` skip pre-releases unless asked (`pipx install --pip-args=--pre codelens-terminal`). `pyproject.toml` must hold the same pre-release version.

## When something goes wrong

- **"Tag … does not match version …"**: delete the tag (`git push origin :refs/tags/v0.3.0 && git tag -d v0.3.0`), fix the version through a pull request, then tag again.
- **Trusted publishing errors (`invalid-publisher`)**: the owner, repository, workflow file name or environment name on PyPI differs from the table above.
- **The upload or GitHub Release step failed**: re-run the failed jobs from the run page. They reuse the files the build job made.
- **A bad release reached PyPI**: files with a given version can never be re-uploaded.
  - **Yank** the release on PyPI (*Manage → Releases → Options → Yank*). Pinned installs keep working, and new installs skip it.
  - Then ship a fixed version, for example 0.3.1.
