#!/bin/sh
# Run before every push.
#
# The site-data guard only works on a machine that holds the denylist, and the denylist lives
# outside the repository on purpose -- so CI cannot catch a leak of site data. This is the only
# gate there is, which means it has to actually block.
#
# It exists because on 2026-09-09 a real theme name from the reference controller reached this
# public repository. The guard caught it. The push happened anyway, because the test run and the
# push were chained in one command instead of the push being gated on the result.
set -e
cd "$(dirname "$0")/.."

# The guard first, in a process of its own, so no other file in the repo runs alongside it. -P and
# --import-mode=importlib keep the repo root off sys.path, and -c holds pytest to pyproject.toml, so
# a file a PR adds can't load into the guard's process or change its options.
# Without a denylist (none here or in the main checkout) it skips rather than fails, and a skip is
# not a pass. Report its skips, and refuse on the INACTIVE one.
guard=$(python -P -m pytest -c pyproject.toml --import-mode=importlib -p no:cacheprovider \
  tests/test_no_site_data.py -q -rs 2>&1) || { echo "$guard"; exit 1; }
case "$guard" in
  *"guard is INACTIVE"*)
    echo "$guard"
    echo
    echo "preflight FAILED -- the site-data guard is INACTIVE (no local/site-terms.txt here or in" >&2
    echo "the main checkout), so nothing checked this push for site data. NOT safe to push." >&2
    exit 1
    ;;
esac

python -m ruff check .
python -m ruff format --check .
python -m pytest tests/ -q
diff custom_components/luxor/strings.json custom_components/luxor/translations/en.json
echo
echo "preflight OK -- safe to push"
