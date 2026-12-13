# AGENTS.md: ha-luxor-landscape

This project follows agentic SDLC v3.0 (`ajguerre1/agentic-sdlc`, `AGENTIC_SDLC.md`). That guide decides anything this file doesn't cover. Where this file is more specific, this file wins.

## Project

- **What it is:** a Home Assistant custom integration for FX Luminaire Luxor landscape-lighting controllers (ZD, ZDC, ZDTWO) over HTTP, installed through HACS. Domain `luxor`, package `custom_components/luxor/`. What users see is in `README.md`; the reasoning, colour and safety included, is in `CONTRIBUTING.md`.
- **Stack:** Python 3.14; Home Assistant 2026.9.0 or later; ruff; pytest with `pytest-homeassistant-custom-component`; hassfest and the HACS action in CI.
- **Modules:** E (releases, `docs/agentic-sdlc/RELEASES.md`) and P (public repo).
- **Live systems:** the Luxor controller the integration drives, over unauthenticated HTTP on the LAN (port 80), one request at a time: a read made while Home Assistant polls can get one of the two refused. Agents may read it, but only with the client's read methods (`ALLOWED_READ_METHODS` in `luxor/const.py`: `ControllerName`, `GroupListGet`, `ThemeListGet`, `ThemeGet`, `ColorListGet`, `ColorWheelListGet`). Never send it an unknown method or an empty-body probe: one such probe ran `IlluminateAll`. `IlluminateAll` and `GroupListDelete` stay denied. Any lighting change, or `save_to_theme`, only after Alvaro says yes to that write in the session; then put back what you found (guide §7). Tests use the captured responses in `tests/fixtures/` and the simulator in `tests/conftest.py`.

## Checks (run before every PR; CI's `gate` runs the same)

```text
pip install ruff pytest pytest-asyncio aiohttp Pillow
python -P -m pytest -c pyproject.toml --import-mode=importlib -p no:cacheprovider tests/test_no_site_data.py -q -rs
ruff check .
ruff format --check .
pytest tests/ --ignore=tests/ha
diff custom_components/luxor/strings.json custom_components/luxor/translations/en.json
```

The site-data guard runs first, in a process of its own, so no other file in the repo runs alongside it, and every file that process loads is in CODEOWNERS (guide §3). `-P` and `--import-mode=importlib` keep the repo root off `sys.path`, and `tests/conftest.py` appends the component directory rather than putting it first, so a new file in either can't load into the guard's process, and `-c pyproject.toml` keeps a new `pytest.ini`, `tox.ini` or `setup.cfg` from changing its options. CI runs it the same way before the full suite. `sh scripts/preflight.sh` runs all five, in this order, and fails on any of them. Run it before every push: it's the only place the site-data check has its denylist. `tests/test_no_site_data.py` reads its denylist from the gitignored `local/site-terms.txt`, which only Alvaro's main checkout has; from a worktree it finds the main checkout's through `git rev-parse --git-common-dir`. Without one, as in CI, the check skips and says the guard is INACTIVE, and preflight then fails instead of saying "safe to push". `tests/ha/` imports Home Assistant, which can't be imported on Windows, so it runs in CI only (`pip install -r requirements-test.txt`, then `pytest tests/`). CI also runs hassfest and HACS validation.

## Lanes

- **Critical** paths are the ones in `.github/CODEOWNERS`: GitHub waits for Alvaro's approval before merging.
- **Routine** is everything else: it merges when CI passes.
- **The agent rule.** Code that acts on a live system, moves money, handles credentials, deletes data or deploys goes under a critical path. Otherwise, add its path to CODEOWNERS in the same PR.

This project's critical paths:
- `luxor/` (the client, its method allowlist and denylist in `luxor/const.py`, colour and palette slots), `light.py`, `button.py` and `scene.py`: they send every command the controller receives. New code that writes to the controller goes there too.
- `data.py`, `store.py`, `config_flow.py` and `const.py`: they decide whether a colour write is allowed, and which palette slot and theme it targets. `const.py` also holds the unique ID and device identifier schemes. `services.yaml` describes `save_to_theme` and its theme selector in the UI; what the service accepts is its schema in `light.py` (`vol.Range(min=0, max=25)`).
- `__init__.py` and `coordinator.py`. `__init__.py` builds the one shared client, whose lock keeps requests to one at a time, and calls `revalidate_slots`, the only call that can turn colour writes off. `coordinator.py` keys groups by number, which decides the group each light commands, and supplies the intensity a colour-only `turn_on` sends and the theme state and membership the scene and slot checks use.
- `migrate.py`: it rewrites entity and device registry entries in place.
- `manifest.json` and `hacs.json`: they set the integration's dependencies, its version, and the Home Assistant version it needs.
- The guards: `.gitignore` (keeps `local/` and `captures/` out), `tests/test_no_site_data.py` and `scripts/preflight.sh`, which runs it, and `tests/__init__.py`, which the guard's process loads along with `tests/conftest.py`.

## Workflow (guide §4)

1. Use one branch and one Orca worktree per task.
2. Write the code and its tests, then run the checks above.
3. Open the PR, using Conventional Commits, with `Closes #n`, the lane and the check output.
4. Run one fix round: fix or answer every review thread, and resolve it. Anything for later becomes an issue labelled `follow-up`.
5. Run `gh pr merge --auto --squash`. If `main` moves on, run `gh pr update-branch`.
6. Clean up once the PR is merged or closed: the branch, the worktree and the scratch (guide §5).

## Never

- Merge by hand, approve a PR, or use admin bypass.
- Force-push, rewrite published history, or delete `main`, `state` or a tag.
- Create a release tag or deploy, except through the release gate with a code Alvaro has just given.
- Act on a live system beyond what **Live systems** above allows (guide §7). Reads of the controller use the client's read methods only. Any write to it, a lighting change or `save_to_theme`, waits for Alvaro's yes to that write in the session, and afterwards you put back what you found. `save_to_theme` writes permanently into the controller's own schedule, and alarm modes are themes too.
- Probe the controller by trying methods (below), or add a method to the client's allowlist without asking.
- Read, print or commit credentials.
- Get around a refusal. Say what was refused, and ask.

## Project notes

- **Public repo, no site data.** Group and theme names are plants and locations on a real property, and the controller has a serial, so a captured response is site data even without credentials. No real addresses, controller, group or theme names in code, tests, docs, commit messages or issues. Tests use documentation addresses (`192.0.2.x`). Captures go in the gitignored `captures/` or `local/`.
- **It replaces `dcramer/hass-luxor` in place,** on the same domain, so entity IDs, device IDs and areas must survive every change. Identity changes go through `migrate.py`, which updates registry records in place and never recreates them.
- **Calling a method commands it.** The controller executes some methods on an empty body, so calling one is the only way to learn whether it exists. Everything goes through the client's allowlist, which also checks required fields before a socket opens.
- **`IlluminateAll` and `GroupListDelete` stay denied.** `IlluminateAll` resets every group's colour across the whole system; `GroupListDelete` deletes a group. There's no all-on. All-off is `ExtinguishAll`, measured not to disturb colour.
- **One request at a time,** over plain HTTP on port 80. The controller refuses a second concurrent request, so both coordinators share one client and its lock. Don't run anything alongside Home Assistant that floods it.
- **Colour lives in the theme.** A group shows whatever colour the last theme painted, so a group-level write is reverted at sunset. The integration writes the theme, then points the group at the same palette slot. Brightness works the same way, which is why `save_to_theme` exists. Read `CONTRIBUTING.md`'s colour and safety sections before touching either.
- **Fixtures are captured, never invented.** Each file in `tests/fixtures/` is a real controller response. The only edits are generic group and theme names and a zeroed serial; every number is what the hardware returned. Don't invent or tidy one: a fixture is a claim about hardware.
- **Python 3.14, not lower.** `homeassistant==2026.9.0` needs 3.14.2, and ruff targets `py314`. On an older interpreter pip quietly resolves an ancient Home Assistant, and the import error looks like a bug here. `pytest-homeassistant-custom-component` is a floor so the weekly run meets new Home Assistant releases. The reasons are in `requirements-test.txt`.
- **HACS installs the latest release, not `main`.** A merge reaches nobody until the next release (`docs/agentic-sdlc/RELEASES.md`).
- **The weekly run can stop.** GitHub turns off a public repo's scheduled workflows after 60 days without activity, as it did to the old `validate.yml` in November 2026. When `weekly.yml` shows as disabled, turn it back on with `gh workflow enable weekly.yml`.
- **The controller has no credentials.** Home Assistant access, when a task needs it, goes through the machine-wide store, as Alvaro's global `CLAUDE.md` says: load it, never read it.
