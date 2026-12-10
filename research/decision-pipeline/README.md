# Research: decision pipeline

Dot posts research reports here. One Markdown file per report, named
`YYYY-MM-DD-short-topic.md`.

## Report format

1. **Question.** What this report set out to answer.
2. **Findings.** Each claim with its source link. Mark anything unverified.
3. **Testable ideas.** For each: the change to the agent bundle (prompt, tools,
   budgets, sub-agents, skills), the failure it targets, and what result would
   show it doesn't work.

## Boundaries

- Do not look up upstream fixes (pull requests, commits, patches) for the
  specific issues in `official/competition/tasks.jsonl`. That would leak answers
  into testing.
- Competition rules, forum threads, harness docs, papers and other agents'
  public techniques are all fine.

## Triage

A session reading a new report adds its testable ideas to the idea queue in
`STATUS.md`, then moves the report to `research/triaged/ (create it if needed)`.
