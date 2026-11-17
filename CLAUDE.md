# Maple Market: notes for Claude

Read **README.md** first (and **research/HANDOFF.md** for the trading/research work): its "Claude: start here" section says what to do on this PC (ask the owner whether
it's the scraping PC or the website PC, then follow that section), and it has the server details, the
secrets' locations and the current status.

Working rules (also in README.md):
- Ask, don't assume; simplest solution first; don't touch unrelated code; say so when unsure.
- Data accuracy matters most: never show or store a reading as verified that wasn't.
- Secrets (SSH key, upload token, review password, AWS keys) never go in git or chat.
- What becomes public on the website is the owner's decision: ask.
- Scraping PC: never move the character inside a Free Market room (exception: the trader's shop-hosting account may
  walk to its store spot); `regress.py` quick mode only (max 5 minutes) unless the owner asks for a full run.
- Trading strategy and pricing are settled (README "Research"; research/automation/OWNER_DECISIONS.md;
  constants in research/optimize/strategy.py): don't change them without asking.
- `git pull` before work; commit and push small changes often (two PCs share this repository).

Linux PC (this one, 2026-11-14): the game runs on its own nested display. Start with `linux/setup_own_display.sh`
(it checks everything, links config.local.json and .venv from ~/MapleMarket into a worktree, and says what's left),
then follow **linux/RUN_ON_OWN_DISPLAY.md**. Never run the scraper without `linux/own_display.sh` and its sandbox (enforced: `task_runner.py` refuses). The game runs in a
sandbox (`linux/sandbox.sh`); its made-up identifiers follow the **identity protocol** there: one identity per account,
kept for good, never shared between accounts, never new per login (owner, 2026-11-16).
