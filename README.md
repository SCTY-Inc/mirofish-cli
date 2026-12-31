# MiroFish

**See what happens after what happens next.**

A command-line tool for rehearsing a decision. You give it a move and the future you want. Simulated players act it out, each knowing only what reaches them. It then traces three orders of effects, works back from what you want, and shows where the two meet or miss.

```bash
mirofish play "Open a second clinic in Newark" \
  --want "In three years, patients wait under a week and staff stay" \
  --option "Extend hours at the first clinic instead"
```

It is a rehearsal, not a forecast. It gives no probabilities.

## How it works

1. **Ground.** Research the real situation on the web and in your files.
2. **Act it out.** A cast of 8 to 10 players, each with goals, limits and a secret, moves in rounds. Everyone acts at once. A referee decides what comes of it and who finds out.
3. **Play forward.** Six lenses and the rehearsal work separately, then their results are merged:
   - *First:* what happens.
   - *Second:* how others respond to that.
   - *Third:* the new normal.
4. **Work back.** List what must become true to reach the future you want, and what you control.
5. **Compare.** Find the steps the move helps, blocks or never touches.
6. **Stress-test.** Judge every option, including doing nothing, in four different futures.
7. **Watch.** Name the warning signs, then check for them later.

## Install

Needs Python 3.11+, [uv](https://docs.astral.sh/uv/) and the `claude` CLI, logged in. `codex` is optional.

```bash
uv tool install git+https://github.com/SCTY-Inc/mirofish-cli
mirofish doctor
```

**Coming from 0.1?** This is a new tool with new commands. The old Twitter and Reddit simulator is kept at the `legacy-oasis` tag:

```bash
uv tool install git+https://github.com/SCTY-Inc/mirofish-cli@legacy-oasis
```

## Commands

| Command | What it does |
|---|---|
| `play "<move>" --want "<future>"` | Full rehearsal |
| `replay [run] --open` | Follow the rehearsal round by round, or through one player's eyes |
| `ask <run> <player> "<question>"` | Question a player, or `all`, about what they lived through |
| `inject <run> "<event>" --round 2` | Rewind, drop an event in, and let the same players carry on |
| `fork <run> "<what if>"` | Replay with one thing changed, and say what that changes |
| `watch <run>` | Search for the warning signs |
| `show [run]` | Print a brief, or progress. Defaults to the latest run |
| `list`, `doctor` | Recent runs; check the setup |

Options for `play`: `--option` and `--file` (both repeatable; pdf, md or txt), `--horizon`, `--rounds` (default 4; 0 skips the rehearsal), `--offline`, `--baseline`, `--models claude:sonnet,codex`, `--background`.

Every command takes `--json`. Results go to stdout and progress to stderr. Exit codes: 0 done, 1 failed, 2 bad input. `<run>` is an id, a unique prefix, or `last`.

Runs are saved in `~/.mirofish/runs/` (change with `MIROFISH_HOME`). `run.json` is the full record, `brief.md` is the readable page and `replay.html` is the rehearsal.

## What it checks for you

- A web claim is dropped if its source never appeared in the search results. Its wording is not checked.
- A file quote is dropped if it is not in the file.
- An effect is "grounded" only if it is first-order and cites real evidence. Second order is always marked inference, third always speculation.
- A player's prompt holds only what reached them. Your goal and files go only to the player making the move.
- An event in the rehearsal is dropped if nothing caused it.
- Each effect shows who found it, so you can see what only the rehearsal added.
- A warning sign counts as seen only if its page came up in the search.

## Limits

- The players are invented. They do not represent, quote or predict any real person or group.
- One rehearsal is one way it could go. Models also tend to agree more than people do.
- The lenses share a model, so they share its blind spots. Agreement between them is not proof. Mixing in `codex` helps a little.
- It cannot speak for the people affected. `--want` is yours to state, and the brief lists who has not been asked.
- Whether three orders beat one good prompt is an open question. `--baseline` saves a plain answer beside the brief so you can judge.

## Privacy

Your move, goal and files go to the model provider. Web research also turns the move and goal into search queries. File contents are never given to a step that searches, but `watch` searches for warning signs that may reflect them. Use `--offline` for anything sensitive; `watch` refuses those runs.

## Credits

Began as a fork of [666ghj/MiroFish](https://github.com/666ghj/MiroFish), a social media simulator. The method here draws on Jerome Glenn's futures wheel, backcasting, the UK Government Office for Science [Futures Toolkit](https://www.gov.uk/government/publications/futures-toolkit-for-policy-makers-and-analysts/the-futures-toolkit-html) and RAND's [assumption-based planning](https://www.rand.org/pubs/monograph_reports/MR114.html).

AGPL-3.0
