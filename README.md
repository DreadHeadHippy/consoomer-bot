# Consoomer-bot

Small Discord bot for the Consoomer community server. Single feature for now: the suggestions flow.

## Suggestions flow
- Post a plain message in the suggestions channel, or use `/suggest title details`.
- The bot reposts it as an embed with yes/no reactions and a discussion thread, and deletes the original.
- The dev sets a status with buttons: Planned, Maybe, No, Shipped (asks for the release version).
  No and Shipped lock the thread. The footer records the vote tally.
- `/top` lists the top open suggestions by votes.
- State lives in the embed footer; the buttons are persistent across restarts.

## Setup
1. Create a bot in the Discord developer portal; enable the Message Content intent.
2. Invite with scopes `bot applications.commands` and permissions: View Channels, Send Messages,
   Manage Messages, Add Reactions, Create Public Threads, Send Messages in Threads, Manage Threads, Embed Links.
3. `cp .env.example .env` and fill it in.
4. `pip install -r requirements.txt` then `python -m consoomer_bot.bot` (or build the Dockerfile).

Run `/setup` in the server (owner only) to build the whole layout; it is safe to re-run and skips anything that exists.
It saves the channel and role IDs to `data/state.json` (a Docker volume), so no IDs are needed in `.env`.

Not yet run or tested against Discord.
