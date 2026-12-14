This is the Conductor's mission queue.

  inbox/    - drop mission files here (.json, .md, or .txt). The Conductor picks them up.
  running/  - a mission being executed right now (auto-recovered to inbox after a crash)
  done/     - finished missions that PASSED, one folder each with report.md + report.json
  failed/   - missions that failed verification or were invalid, with honest reports

Copy any file from ..\examples\ into inbox\ to try one.
A plain .txt or .md file works too - the whole file becomes the mission goal.
