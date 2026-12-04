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

    client -->|F1 HTTPS JSON requests| api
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
| F1 | API client → TaskBoard API | HTTP requests: task JSON bodies, headers (API key after Step 4) | Yes: Internet → runtime |
| F2 | TaskBoard API → API client | Task data, error messages | Yes: runtime → Internet |
| F3 | TaskBoard API → Tasks store | Tasks read and written (in-memory dict today, a database later) | No |
| F4 | TaskBoard API → Logs | Access log lines and errors (uvicorn) | No |
| F5 | Developer → GitHub repository | Code, tests and `.github/workflows/ci.yml`, through pull requests | Yes: developer laptop → GitHub |
| F6 | GitHub repository → CI runner | Checked-out code and the workflow that decides what runs | No (both in delivery chain) |
| F7 | Third-party actions → CI runner | `actions/checkout`, `setup-python`, `upload-artifact` code | Yes: external code enters the runner |
| F8 | CI runner → GitHub repository | Check results (required for merge) and junit artifacts | No |
| F9 | GitHub repository → TaskBoard API | Code of `main` that gets deployed | Yes: delivery chain → runtime |

## 2. Threats

## 3. Accepted risks
