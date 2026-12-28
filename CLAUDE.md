# binday

A private Alexa skill and Echo Show widget that shows the next bin collection for one address. It's one Python function on AWS Lambda, run by Alexa and by a timer. The [README](README.md) explains how it works and why, and the [setup guide](docs/setup.md) covers deploying it.

## Commands

```bash
uv sync --locked                                        # after changing dependencies: uv lock && uv sync
uv run --no-sync pytest -q                              # add --cov for coverage, as CI does
uv run --no-sync ruff check . && uv run --no-sync ruff format --check .
uv run --no-sync mypy
uv run --no-sync cfn-lint template.yaml access.yaml
```

CI runs all of these, and they must pass. No test touches AWS, the council or an Echo, and new ones shouldn't either.

`uv run binday` makes a real request to the council and needs a filled-in `.env`. Don't deploy, or run `binday deploy` or `sync-config`, unless you're asked to.

## Layout

The README has a table of the main files. What it doesn't say:

- `skill.py` is the Lambda entry point and `cli.py` is the terminal command. Only `cli.py` uses `python-dotenv`, which isn't installed on Lambda.
- `src/requirements.txt` is what Lambda installs, at the versions in `uv.lock`. A new or updated runtime dependency has to change in both. A test checks this. `boto3` comes with Lambda, so it's only a dev dependency.
- The widget (`skill-package/dataStorePackages/binday/documents/document.json`) and the full-screen versions (`src/binday/fullscreen.json` for the next collection, `fullscreen_list.json` for a question about one bin) must have identical `graphics`. A test checks this.
- `binday package` copies `skill-package/` to `build/` and adds the Lambda address. Edit the original, never the copy.
- After changing the widget, increase `version` in its `manifest.json`.

## Rules that are easy to break

- **Deploying code can't change permissions.** Every role and policy lives in `access.yaml`, which only an administrator deploys. Never add one to `template.yaml`. If the app needs a new permission, change `access.yaml` and say in the pull request that it has to be deployed separately.
- **Never use the default AWS profile.** It may belong to another account. Commands name the `binday` profile, or `binday-admin` for permissions.
- **Never show half an answer.** The council gives only each bin's next date, so out-of-date results can leave a bin out. Say the dates are unknown instead of guessing. `known_collection` in `answer.py` is the only place that decides, so use it for anything that shows or says the next collection.
- **Send the widget dates, not words** like "tomorrow". It works those out itself, so it stays right when an update is missed.
- **Keep personal details out of Git.** The repository is public. Addresses, council URLs and credentials belong in `.env`, and tests use made-up ones. Never name the owner's council or area, including in commits and pull requests.

## Style

- Small functions and frozen dataclasses, fully annotated. Prefer the standard library to a new dependency.
- Comment only to explain a "why" that isn't obvious from the code.
- British spelling, in code as well as text (`lid_colour`).
- Text for users is short, plain English with no jargon, including error messages.
- Tests are named after behaviour, such as `test_bin_day_stays_until_midnight`. Fake the outside world, not our own logic.
- Commit subjects follow Conventional Commits (`feat:`, `fix:`, `docs:`, `ci:`) and say what changes for the reader. The body explains why, in plain sentences.
- Pin GitHub Actions by commit SHA, with the version in a comment.
