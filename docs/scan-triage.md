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
