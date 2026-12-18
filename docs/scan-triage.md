# Scan triage

Session 4: findings of the scanners on TaskBoard, with a human decision for each one.
Decisions follow the four responses of session 3: mitigate (fix), eliminate, transfer,
accept, plus *false positive* when the pattern is not dangerous here.

## SAST (Bandit)

First scan: `bandit -r app tests`. Gate used in CI: `bandit -r app -ll -ii`
(medium severity or higher, medium confidence or higher).

| ID | Tool | Rule | Location | Severity / confidence | Decision | Reason | Fixed in |
|----|------|------|----------|-----------------------|----------|--------|----------|
| F1 | Bandit | B602 | app/routers/debug.py:15 | High / High | Fix (eliminate) | `/debug/ping?host=example.com;cat /etc/passwd` runs `cat /etc/passwd` on the server: with `shell=True` and an f-string, anyone on the Internet runs any shell command. A list of arguments without a shell would stop the injection, but a public API has no reason to run commands on its server at all, so the endpoint is removed. | `fix(security): address Bandit findings in debug router` |
| F2 | Bandit | B307 | app/routers/debug.py:22 | Medium / High | Fix (eliminate) | `eval` runs any Python expression, e.g. `__import__('os').system('id')`: remote code execution. A calculator is not a TaskBoard feature, so the endpoint is removed instead of being replaced by `ast.literal_eval`. | same commit |
| F3 | Bandit | B324 | app/routers/debug.py:28 | High / High | False positive | MD5 is only used as a cache key (ETag) for public text: it protects no password, signature or secret, so a collision costs nothing. Made explicit in code with `hashlib.md5(..., usedforsecurity=False)`, which Bandit accepts; no `# nosec`. | same commit |
| F4 | Bandit | B105 | app/routers/debug.py:9 | Low / Medium | Fix (eliminate) | A token written in the code is readable by anyone who can read the repository, and `/debug/admin` let anyone on the Internet guess it with no limit. A secret belongs in an environment variable (as `TASKBOARD_API_KEY` in session 3), and a public endpoint must not say whether a token is the admin one: constant and endpoint removed. The value stays in the Git history, see the secrets section. | same commit |
| F5 | Bandit | B404 | app/routers/debug.py:3 | Low / High | Fix | Only says "be careful with subprocess". It disappears with F1: `subprocess` is no longer imported. | same commit |
| F6 | Bandit | B101 | tests/ (33 findings) | Low / High | False positive | Not scanned any more: the gate runs on `app` only. See the question below. | — |

**Why is `assert` a problem in application code but normal in tests?** Python removes
every `assert` when it runs with `-O`, so a security check written as an `assert` in the
application silently disappears in production, while pytest relies on `assert` to report
failures and tests never run with `-O`.

**Would the `-ll` gate have stopped the hardcoded token (B105, low severity)?** No: `-ll`
only reports medium severity and above, so F4 would have passed the CI gate. The secret
scanner (gitleaks, Step 4) is better placed to catch it, because it looks for values that
look like keys and tokens, in the files and in the whole Git history.

Result after the fix: `bandit -r app -ll -ii` exits with 0, and `bandit -r app` reports no
issue at all.

## SCA (pip-audit)

Scan: `pip-audit -r requirements.txt`. One row per vulnerable package.

| ID | Tool | Rule | Location | Severity / confidence | Decision | Reason | Fixed in |
|----|------|------|----------|-----------------------|----------|--------|----------|
| F7 | pip-audit | CVE-2024-22195, CVE-2024-34064, CVE-2024-56201, CVE-2024-56326, CVE-2025-27516 (PYSEC-2026-1471 to 1475) | requirements.txt: `jinja2==3.1.2` | 5 known vulnerabilities, fixed in 3.1.3 to 3.1.6 | Fix (eliminate) | `grep -rn jinja2 app/ tests/` finds nothing: the package was added "for next sprint" and is not used anywhere. A dependency we do not use is pure risk, so it is removed instead of upgraded. When the HTML export is really built, it will add the latest Jinja2 (3.1.6 or later) and pip-audit will check it. | `fix(deps): remove or upgrade vulnerable dependencies` |

No other package is reported: FastAPI, Starlette, Pydantic, Uvicorn and their own
dependencies have no known vulnerability at the time of the scan. After the fix,
`pip-audit -r requirements.txt` ends with *No known vulnerabilities found*.

**One vulnerability in detail: CVE-2024-56326 (GHSA-q2x7-8rv6-6q7h).** The Jinja sandbox
does not detect every indirect call to `str.format`, so an attacker who controls the
*content* of a template can escape the sandbox and run arbitrary Python code on the
server. TaskBoard is exposed only if it renders templates whose content comes from users
(for example an HTML export where a user writes their own template). Today it renders no
template at all, so it is not exposed, and with the package removed it cannot become
exposed by accident.

**Keeping dependencies up to date.** `.github/dependabot.yml` asks Dependabot for a weekly
pull request for every newer version of a `pip` dependency and of a GitHub Action
(including the actions pinned by SHA in session 2). Each of these pull requests runs our
pipeline, so an upgrade that breaks the tests is caught before it is merged.

## Secrets (gitleaks)

Scans: `gitleaks dir -v .` (files as they are now) and `gitleaks git -v .` (every commit
of the history), gitleaks 8.28.0.

| ID | Tool | Rule | Location | Severity / confidence | Decision | Reason | Fixed in |
|----|------|------|----------|-----------------------|----------|--------|----------|
| F8 | gitleaks | taskboard-token (custom, `.gitleaks.toml`) | app/routers/debug.py:9 in commit `c94ea54` (history only) | Secret in Git history | Accept | Fake token from the lab (`ADMIN_TOKEN`), never valid anywhere: there is nothing to revoke. A real one would have been revoked and replaced first, then cleaned up. Its fingerprint is the only line of `.gitleaksignore`. | `chore(security): record fake lab token as revoked` |

**The default rules missed it.** With the default configuration, gitleaks reports no leak
at all, neither in the files nor in the history: its `generic-api-key` rule ignores values
that contain common words such as `admin`, and `tb_admin_...` is a format we invented, so
no provider-specific rule knows it. We added one rule for our own format in
`.gitleaks.toml` (`tb_<role>_<random>`, on top of all the default rules). With it, the
history scan finds the token and the files scan does not.

The fake key used by the tests since session 3 (`test-key-not-a-secret`) and the
placeholders of `.env.example` (`change-me`) are not reported: they are low-entropy words,
not random strings.

**1. Why does the history scan find the token while the files scan does not?** Step 2
removed the line from `debug.py`, so the current files no longer contain it. But Git keeps
every version of every file: commit `c94ea54` still contains the token, and `gitleaks git`
reads every commit, not only the last state.

**2. Our branch is pushed: who can read that commit today?** Anyone who can see the
repository (us, the instructor, every collaborator), every existing clone, and every fork.
`git log -p` or the commit page on GitHub shows the value, even after the line is deleted.

**3. If the token were real, why would deleting the line, or even rewriting the history,
not be enough?** Once pushed, the value must be considered known: clones, forks, caches and
CI logs keep copies that a history rewrite does not reach. The token itself must be revoked
and replaced by a new one (stored in an environment variable, like `TASKBOARD_API_KEY`);
only then is cleaning the history useful.

**Would GitHub secret scanning have recognised `tb_admin_...`?** No. GitHub recognises the
formats of known providers (AWS, Stripe, GitHub tokens…) and a format we invented is not
one of them; push protection would have let it through. Gitleaks with its default rules
missed it too. One tool alone gives a false feeling of safety: each tool sees what its
rules describe, so we combine them and add rules for our own secret formats.

## CI gates

Three jobs in `.github/workflows/ci.yml`, required on `main` with the four checks of
session 2 (seven required checks in total), actions pinned by commit SHA:
`SAST (Bandit)` runs `bandit -r app -ll -ii`, `SCA (pip-audit)` runs
`pip-audit -r requirements.txt`, `Secrets (gitleaks)` scans the whole history
(`fetch-depth: 0`) with our `.gitleaks.toml` and `.gitleaksignore`.
Proof: PR #15 put back `shell=True` in a `subprocess.run` call; `SAST (Bandit)` failed
(B602), the six other checks passed, and GitHub blocked the merge. The PR was closed
without merging and its branch deleted.

## Limits

**Which threats of session 3 did the scanners find, and which could they never find?**
None of T1 to T14 was reported directly: the scanners found problems in *new* code and
dependencies (shell injection, `eval`, a hardcoded token, a vulnerable library). They can
never find T2 (a caller reading or deleting another user's task), T3 (no rate limit),
T5 (no audit line on delete) or T6 (no TLS), because these are missing controls and
business rules, not dangerous patterns: the code is "correct" Python, it just does not
check who owns a task. Only a threat model, a review or a test written from a
requirement (SR-2, SR-3, SR-5) can catch them.

**Did a scanner find something the threat model had missed?** Yes, two threats, now in
`docs/threat-model.md`: T15 (an endpoint that runs user input in a shell or `eval`,
risk 9) and T16 (a vulnerable dependency entering `requirements.txt`, risk 3).

**How many findings were false positives?** One in the application code: B324 (MD5 used
as a cache key), made explicit with `usedforsecurity=False`. Plus the 33 B101 `assert`
findings in `tests/`, which are normal in pytest; we scan only `app/`. The opposite also
happened: gitleaks with its default rules missed the planted token (a false negative).
If the gates were full of false positives, the team would stop reading them, add bare
`# nosec` everywhere or remove the gate, and the next real finding would pass unseen.

**What would make us change the SAST thresholds (`-ll -ii`)?** Lowering them to `-l`
once TaskBoard handles real secrets and user data, because the hardcoded token (B105)
was only low severity and passed the current gate; or raising them if a new rule fills
the gate with low-confidence noise that the team starts to ignore.

