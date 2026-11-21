# Maple Market: notes for Claude

Read README.md first (its "Claude: start here" section; research/HANDOFF.md for trading and research), `git pull` before work, and commit and push small changes often: two PCs share this repository.
Ask, don't assume: keep it simple, don't touch unrelated code, never show or store unverified data as verified, and ask the owner before changing trading strategy or pricing or anything that goes public on the website.
Secrets (SSH key, upload token, review password, AWS keys) never go in git or chat.
Scraping: never move the character inside a Free Market room, run `regress.py` in quick mode only, and on Linux run the game only through `linux/own_display.sh` and its sandbox, one identity per account kept for good (linux/RUN_ON_OWN_DISPLAY.md).
