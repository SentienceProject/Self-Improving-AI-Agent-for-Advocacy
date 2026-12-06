# Examples

Real outputs of this workspace: what it saved in `workspace/outbox/`, as written. They're here so you can judge
the quality, and the cost, before setting anything up.

**These are the best results so far, not typical ones.** They come from the maintainer's own copy, in hardened mode,
with a paper corpus and ChatGPT and Gemini set up as outside models. In side-by-side tests on everyday
animal-advocacy tasks, the workspace did only slightly better than a carefully prompted plain Claude Code session.
Where it helps most is shown here: work where checking matters, so the fact-checker, citation checker and outside
reviews have something to catch.

| File | What was asked | What it shows | Cost | Time |
|---|---|---|---|---|
| [arizona-heat-plan-animals.md](arizona-heat-plan-animals.md) | One line from the workspace's own ranked list of neglected animal-advocacy actions for the Phoenix area: draft animal events ("injects") for emergency exercises on extreme heat plus a multi-day grid outage, and a heat-season tripwire. The workspace chose the task itself and did it in an unattended session, with no one to answer questions. | A ready-to-send package for Arizona's heat planners: a cover note, one sentence for each phase of the state's catastrophic-heat scenario, five exercise injects and a one-page tripwire. Its notes include **"What changed after review"**. The fact-checker found that the state's emergency plan already tasks the Department of Agriculture with helping farms get "generators and fuel supplies", so the ask became "exercise a duty you already wrote". The sources also contradicted the first draft's central claim (that animals die on day two or three of an outage, not at start-up), so the thesis was rewritten and the day-two point is now marked as an inference. | roughly $9.50–10, the session's own estimate across restarts; the same session also drafted a short post | about 3 hours, including waits after usage limits |
| [citation-drift-audit.md](citation-drift-audit.md) | A pilot audit of how faithfully later papers and posts cite five much-quoted AI-welfare claims (Butlin et al. 2023, Long et al. 2024, Chalmers 2023, and two surveys): 70 citing passages, each coded as faithful or as hedge dropped, scope shifted, misstated or inverted. | A small study run end to end: a codebook fixed before collecting data, two blind coders (agreement measured, kappa 0.77), analysis code run in the sandbox, and a fact-checker who re-read the disputed passages in the citing papers. It found a blog quoting Butlin et al. as saying their analysis "shows" what they wrote it "suggests". | not recorded (an extended run) | not recorded |

**Edits.** None: both are copied unchanged. They still carry their working notes (sources lists, run IDs, pre-send
checks, an "unsourced" tag), because that's what the workspace hands you.

**Read them as drafts.** No person has checked every fact.
- The heat package hasn't been sent; its notes list the checks still needed first, such as who maintains the plan's
  scenario appendix. It read that appendix from a third-party copy of the plan and read only part of the plan. Its
  key day-two point is reasoned rather than documented, and officials consider a heat wave plus a major grid failure
  unlikely; the notes say both.
- The audit's coders, drafter and fact-checker were all the same AI model, so they may share blind spots; the
  audit says so itself. With five confirmed distortions, its "lean toward soon" could be chance.
