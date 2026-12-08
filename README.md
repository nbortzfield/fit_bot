# Fit Bot

A Discord bot for #the-gang-saves-mens-fashion. Post fits, rate them 0–10, comment, and get weekly, monthly and yearly leaderboards.

## How it works

| Command | What it does |
|---|---|
| `/fit image:<photo> caption:<optional>` | Posts a fit. Only works in the fits channel. The bot saves its own copy of the image, posts the fit with a **Rate** button and opens a comment thread. |
| **Rate** button | Opens a 0–10 picker. You can change your score until ratings close. You can't rate your own fit. Scores are anonymous: only the average and how many people rated are shown. |
| Thread replies | Every message in a fit's thread is saved as a comment (edits included). |
| `/fits [user]` | Someone's fit history and all-time average. |
| `/viewfit <number>` | One fit with its image, ratings and recent comments. |
| `/leaderboard <week/month/year> [current/previous]` | Shows a leaderboard on demand. |

**Rules**
- A person's score is the **average of their fits' averages**, so every fit counts once however many people rated it. Unrated fits don't count yet.
- A fit belongs to the week, month and year it was **posted** in, even if ratings come in later.
- Times use Central Time (`America/Chicago`, which switches between CST and CDT on its own).
- Leaderboards post automatically at 9am Central: weekly on Mondays, monthly on the 1st and yearly on Jan 1. Periods with no fits are skipped.
- Ratings stay open until the **yearly** board for that fit's year is posted, then close for good. Weekly and monthly boards are snapshots of the scores at the time they post.
- Fits can't be removed. The bot posts them, so the person who submitted one can't delete it.

## 1. Create the bot in Discord

1. Go to https://discord.com/developers/applications → **New Application**.
2. **Bot** tab → **Reset Token** → copy it (this is `DISCORD_TOKEN`).
3. Same tab: turn on **Message Content Intent** (needed to save comments).
4. **OAuth2 → URL Generator**: scopes `bot` and `applications.commands`. Bot permissions: View Channels, Send Messages, Send Messages in Threads, Create Public Threads, Embed Links, Attach Files, Read Message History. Open the generated URL to invite the bot.
5. In Discord: Settings → Advanced → **Developer Mode** on. Right-click the server → Copy Server ID (`GUILD_ID`). Right-click the fits channel → Copy Channel ID (`FITS_CHANNEL_ID`).

## 2. Run it locally (optional, for testing)

Needs Python 3.9 or newer. On Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env   # then fill it in
.venv\Scripts\python -m fitbot
```

Tests: `.venv\Scripts\python -m pytest`. On Mac/Linux, use `python3` and `.venv/bin/` instead.

## 3. Deploy to a VPS (Hetzner)

Hetzner's US servers are in Ashburn, VA and Hillsboro, OR, and there's no Midwest location. Location barely matters for a Discord bot, so pick **Ashburn**. The cheapest shared-CPU plan is plenty. Use Ubuntu 24.04.

The repo is private, so the server needs a key to download it. On GitHub: Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token. Pick **Only select repositories** → `fit_bot`, and under Repository permissions set **Contents: Read-only**. Copy the token. It can only read this one repo, and it gets saved on the server so `git pull` works later.

On the server, as root (replace `YOUR_TOKEN`):

```bash
apt update && apt install -y python3-venv git
useradd --system --home-dir /opt/fitbot fitbot
git clone https://x-access-token:YOUR_TOKEN@github.com/nbortzfield/fit_bot.git /opt/fitbot
cd /opt/fitbot
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env          # fill in token + IDs
chown -R fitbot:fitbot /opt/fitbot && chmod 600 .env
cp deploy/fitbot.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now fitbot
journalctl -u fitbot -f                     # watch the logs
```

To update later: `cd /opt/fitbot && sudo -u fitbot git pull && systemctl restart fitbot`.

## Backups

Everything lives in `/opt/fitbot/data`: `fitbot.db` and `images/`. Turn on Hetzner's server backups (a small add-on cost), or copy that folder off the server now and then (for example with `scp -r root@YOUR_SERVER_IP:/opt/fitbot/data fitbot-backup`).
