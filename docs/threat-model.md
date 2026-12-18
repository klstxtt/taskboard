# TaskBoard threat model

## 1. Data flow diagram

```mermaid
flowchart LR
    subgraph internet [Internet, untrusted]
        client[API client]
    end

    subgraph runtime [TaskBoard runtime]
        api([TaskBoard API])
        db[(Tasks store)]
        logs[(Logs)]
    end

    subgraph delivery [Delivery chain]
        dev[Developer]
        repo[(GitHub repository)]
        runner([CI runner - GitHub Actions])
        actions[Third-party actions]
    end

    client -->|F1 HTTPS JSON requests + X-API-Key| api
    api -->|F2 JSON responses| client
    api -->|F3 read / write tasks| db
    api -->|F4 log lines| logs
    dev -->|F5 git push code + workflow| repo
    repo -->|F6 code + workflow on push / PR| runner
    actions -->|F7 action code pinned by SHA| runner
    runner -->|F8 check status + test reports| repo
    repo -->|F9 deployment of main| api
```

| Flow | From → To | What moves | Crosses a boundary? |
|------|-----------|------------|---------------------|
| F1 | API client → TaskBoard API | HTTP requests: task JSON bodies, `X-API-Key` header on every `/tasks` request | Yes: Internet → runtime |
| F2 | TaskBoard API → API client | Task data, error messages | Yes: runtime → Internet |
| F3 | TaskBoard API → Tasks store | Tasks read and written (in-memory dict today, a database later) | No |
| F4 | TaskBoard API → Logs | Access log lines and errors (uvicorn) | No |
| F5 | Developer → GitHub repository | Code, tests and `.github/workflows/ci.yml`, through pull requests | Yes: developer laptop → GitHub |
| F6 | GitHub repository → CI runner | Checked-out code and the workflow that decides what runs | No (both in delivery chain) |
| F7 | Third-party actions → CI runner | `actions/checkout`, `setup-python`, `upload-artifact` code | Yes: external code enters the runner |
| F8 | CI runner → GitHub repository | Check results (required for merge) and junit artifacts | No |
| F9 | GitHub repository → TaskBoard API | Code of `main` that gets deployed | Yes: delivery chain → runtime |

## 2. Threats

Scoring: L = likelihood, I = impact (1 to 3), Risk = L × I. Sorted by risk, highest first.

| ID | Element | STRIDE | Threat | L | I | Risk | Response |
|----|---------|--------|--------|---|---|------|----------|
| T1 | F1 Client → API | S | Anyone on the Internet can call every `/tasks` endpoint: there is no authentication, so an anonymous caller reads, edits and deletes all tasks | 3 | 3 | 9 | Mitigate: [SR-1](security-requirements.md), API key in `X-API-Key`, fail closed (done in PR #10) |
| T2 | TaskBoard API | E | Any caller can update or delete any task by iterating IDs 1, 2, 3…: there is no ownership check, so one client destroys every other user's tasks (OWASP API1 BOLA) | 3 | 3 | 9 | Mitigate: [SR-2](security-requirements.md), per-user accounts and an owner check on every task route |
| T3 | Tasks store | D | An attacker loops `POST /tasks` with no rate limit and no quota: the in-memory store grows until the process runs out of memory and the service is down for everyone (OWASP API4) | 3 | 3 | 9 | Mitigate: [SR-3](security-requirements.md), rate limiting per client and a maximum number of tasks |
| T15 | TaskBoard API | E | A new endpoint passes user input to a shell or to `eval` (found by Bandit in session 4: `/debug/ping` with `shell=True`, `/debug/calc` with `eval`), so anyone on the Internet runs commands on the server | 3 | 3 | 9 | Eliminate: dangerous debug endpoints removed; Mitigate: SAST gate (Bandit) required on every PR, see [scan-triage](scan-triage.md) F1, F2 |
| T4 | CI runner | I | A pull request that changes `ci.yml` (e.g. `permissions: write-all`, `persist-credentials: true`, an extra `run:` step) lets a malicious step read the `GITHUB_TOKEN` or future secrets and send them out | 2 | 3 | 6 | Mitigate: [SR-4](security-requirements.md), least-privilege `permissions`, `persist-credentials: false`, mandatory review of `.github/` changes |
| T5 | Logs | R | `DELETE /tasks/{id}` writes no audit line: when a task disappears, nobody can prove which client deleted it or when | 3 | 2 | 6 | Mitigate: [SR-5](security-requirements.md), audit log line on every delete (id, time), never the key |
| T6 | F1 Client → API | I | If the API is exposed over plain HTTP, someone on the network reads task contents and, after Step 4, the API key in clear text | 2 | 3 | 6 | Transfer: TLS terminated by the hosting platform / reverse proxy |
| T7 | Developer | S | An attacker who steals one pair member's GitHub password pushes code under that identity and opens PRs that look legitimate | 2 | 3 | 6 | Mitigate: 2FA on both accounts, approval by the other member required on `main` |
| T8 | F1 Client → API | D | A client sends a 50 MB JSON body: it is read and parsed before Pydantic applies the 200 / 2 000 character limits, which slows the API for everyone | 3 | 2 | 6 | Mitigate: request body size limit at the proxy or in a middleware |
| T9 | Tasks store | D | Every restart or crash of the process wipes all tasks, because they live only in memory | 2 | 2 | 4 | Accept (see section 3) |
| T10 | Third-party actions | T | The owner of `actions/checkout`, `setup-python` or `upload-artifact` (or an attacker who compromises them) moves a tag to malicious code that then runs in our runner | 1 | 3 | 3 | Mitigate: actions pinned by full commit SHA (done in PR #8) |
| T11 | GitHub repository | T | A collaborator with admin rights pushes straight to `main`, skipping review and the CI checks, and that code is what gets deployed | 1 | 3 | 3 | Mitigate: `protect-main` ruleset with no bypass, PR + approval + 4 required checks (done in session 2) |
| T12 | Logs | I | A future debug log line prints request headers, so the `X-API-Key` ends up in log files readable by more people than the key itself | 1 | 3 | 3 | Mitigate: never log the `X-API-Key` header |
| T13 | F9 Repository → API | T | The deployment step is not defined yet: code could be deployed from a branch or a commit whose CI is red | 1 | 3 | 3 | Accept (see section 3) |
| T16 | GitHub repository | T | A dependency with known vulnerabilities enters `requirements.txt` (found by pip-audit in session 4: `jinja2==3.1.2`, 5 CVEs), and its flaws ship with TaskBoard | 1 | 3 | 3 | Eliminate: unused package removed; Mitigate: SCA gate (pip-audit) required on every PR and Dependabot, see [scan-triage](scan-triage.md) F7 |
| T14 | F2 API → Client | I | `/docs` and `/openapi.json` publish the full API map to anyone, and 422 errors echo the rejected input back | 3 | 1 | 3 | Accept (see section 3) |

STRIDE coverage: S (T1, T7), T (T10, T11, T13, T16), R (T5), I (T4, T6, T12, T14), D (T3, T8, T9), E (T2, T15).
Delivery chain: T4, T7, T10, T11, T13, T16.
T15 and T16 were added in session 4, after the scanners found them (see `docs/scan-triage.md`).

## 3. Accepted risks

- **T9 (restart wipes tasks)**: acceptable while TaskBoard is a lab project with no real users and no data worth keeping. Review when the in-memory store is replaced by a database.
- **T13 (undefined deployment)**: nothing is deployed today, so there is no deployment to tamper with. Review in session 5, when a deployment step is added to the pipeline: it must deploy only `main` after a green run.
- **T14 (public API docs, echoed input)**: the API map gives little to an attacker once `/tasks` requires a key, and 422 messages only echo what the caller sent. Review before any public deployment (disable `/docs` in production).

## 4. Review

- **Does the diagram still match the code on `main`?** Yes, after one update: flow F1 now
  carries the `X-API-Key` header, because every `/tasks` request needs it since PR #10.
  The three zones and the other flows are unchanged.
- **Did we cover every STRIDE letter and every element?** Every letter: S (T1, T7),
  T (T10, T11, T13), R (T5), I (T4, T6, T12, T14), D (T3, T8, T9), E (T2). Every process,
  data store and delivery chain element has at least one threat. The API client is only
  covered through flow F1, and flows F3 to F8 have no threat of their own: to look at in
  the next revision.
- **Is every threat with a risk of 6 or more mitigated, planned or accepted?** Yes, none
  of them is accepted. In place: T1 (SR-1, API key) and T4 (SR-4, read-only workflow
  permissions, `persist-credentials: false`). Planned: T2 (SR-2), T3 (SR-3), T5 (SR-5),
  T6 (TLS at deployment), T7 (2FA and required approval), T8 (body size limit).
- **Is at least one mitigation verified by a test that runs in CI?** Yes: SR-1 is verified
  by the five tests of `tests/test_auth.py`. PR #10 contains a red run on a fail-open
  commit, caught by `test_fails_closed_without_configured_key`, then a green run after
  the revert.
- **What would make us update this model?**
  1. Adding users and accounts: the single shared key is replaced by per-user identities,
     which changes T1 and T2 and makes SR-2 implementable.
  2. Adding a deployment step (session 5): flow F9 becomes real, so T13 is no longer
     acceptable and secrets enter the pipeline.
- **Which threat did your partner find that you had missed?** Arthur found T4: a pull
  request that changes `ci.yml` can leak the `GITHUB_TOKEN`. Alexandre had only looked
  at the API, not at the pipeline itself.
