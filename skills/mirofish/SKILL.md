---
name: mirofish
description: Rehearse a decision before making it. Simulated players act a move out, then it traces first, second and third-order effects, works back from a wanted future, and stress-tests options. Use for strategy, launches, policy, partnerships or pricing with several players and a horizon of months or years. Not for quick reactions, copy testing or forecasts.
---

# MiroFish

1. **Get the goal from the person.** `--want` is the future they want and for whom. Ask if they have not said. Never write it for them.
2. **Start it in the background.** A run takes several minutes.
   ```bash
   mirofish play "<move>" --want "<future>" --option "<alternative>" --background
   mirofish show <run>          # progress, then the brief
   ```
   Add `--file` for documents and `--offline` if the move is sensitive, because research sends it to a search engine.
3. **Read `run.json` with `show <run> --json`.** Start with `brief`, `notes`, `stress` and `meeting.gap`.
4. **Report** the bottom line, the effect that is easy to miss, the gap, the weakest link, and anything in `notes`. Say which effects are grounded, inference or speculation. Never turn lens counts into probabilities.
5. **Use the rehearsal.** `replay <run>` shows every move. Tell the person the turning point and any effect whose `raised_by` is only `rehearsal`. Then question whoever drove it: `mirofish ask <run> P3 "Why did you walk away?"`. Players are invented: say "a simulated buyer", never "buyers say".
6. **Push on it.** Take the weakest link and run `mirofish fork <run> "<the opposite is true>"`. If the decision changes, say what it depends on. For a shock partway through, use `mirofish inject <run> "<event>" --round 2`.
7. **Come back.** `mirofish watch <run>` checks the warning signs.

It does not speak for the people affected. Point out who is listed under `back.not_asked`.
