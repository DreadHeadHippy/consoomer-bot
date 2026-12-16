# Consoomer-bot

Small Discord bot for the Consoomer community server: suggestions flow, release announcements and S-/B- tracking IDs.

## Suggestions flow
- Post a plain message in the suggestions channel, or use `/suggest title details`.
- The bot reposts it as an embed with yes/no reactions and a discussion thread, and deletes the original.
- The dev sets a status with buttons: Planned, Maybe, No, Shipped (asks for the release version).
  No and Shipped lock the thread. The footer records the vote tally.
- `/top` lists the top open suggestions by votes.
- Each suggestion gets a short ID (`S-12`), shown at the start of the footer.
- State lives in the embed footer; the buttons are persistent across restarts.

## Releases and tracking IDs
- Release notes arrive through a drop folder, so no GitHub token is needed. The bot checks `RELEASE_INBOX`
  (default `/app/inbox`, bind-mounted from `./inbox`) every 30 seconds for `*.md` files. The file name is the
  release tag (`v0.11.0.md`) and the content is that version's CHANGELOG section.
- Each new file is posted to the announcements channel as an embed (title = tag, notes trimmed to 4000 chars),
  then moved to `inbox/done/` so it is never posted twice. Files touched in the last 5 seconds are skipped, so
  writers should write `v0.11.0.md.tmp` and rename it. Names that are not a plain tag are ignored.
- If the notes contain `S-<n>`, that suggestion is marked "Shipped in <tag>" (thread locked, buttons removed).
  Suggestions already shipped or declined are skipped. The bot looks through the last 500 messages of the suggestions channel.
- New threads in `#bug-reports` get a reply "Tracking as B-<n>". If the notes contain `B-<n>`, the thread gets the
  `fixed` tag (replacing `open`/`confirmed`) and a "Fixed in <tag>" reply. A short summary is posted under the announcement.
- Counters and the B-n thread map are stored in `data/state.json`.
- Changing `.env` needs a recreate: `docker compose -p consoomer-bot up -d --force-recreate`.
- Release workflow step (to add in the Consoomer repo): on a version tag, a job on the Unraid runner extracts the
  tag's section from `CHANGELOG.md` and writes it to `/mnt/user/appdata/consoomer-bot/inbox/<tag>.md` through
  `docker run --rm -v /mnt/user/appdata/consoomer-bot/inbox:/inbox ...`, the same pattern Pedro's deploy uses.

## Future work
- `/verify`: check a license key and grant the Supporter role. Blocked until Paddle and key generation exist.

## Setup
1. Create a bot in the Discord developer portal; enable the Message Content intent.
2. Invite with scopes `bot applications.commands` and permissions: View Channels, Send Messages,
   Manage Messages, Add Reactions, Create Public Threads, Send Messages in Threads, Manage Threads, Embed Links, Manage Channels and Manage Roles (for /setup).
3. `cp .env.example .env` and fill it in.
4. `pip install -r requirements.txt` then `python -m consoomer_bot.bot` (or build the Dockerfile).

Run `/setup` in the server (owner only) to build the whole layout; it is safe to re-run and skips anything that exists.
It saves the channel and role IDs to `data/state.json` (a Docker volume), so no IDs are needed in `.env`.

Not yet run or tested against Discord.
