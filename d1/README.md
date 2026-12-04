# Sellbird for D1 by Dreisam (Uzbekistan and Central Asia)

This fork adds what selling D1 in Uzbekistan needs:

- **Russian and Uzbek.** Sellbird reads clinic, pharmacy and club websites in Russian, Uzbek Latin and Uzbek Cyrillic. It finds the decision maker ("Главный врач", "Bosh shifokor", "Директор", "Asoschisi"), turns Cyrillic names into email addresses ("Тошматов" → `toshmatov@`), and writes each email in the language of that business's own website. Replies such as "Не пишите мне больше" or "Boshqa yozmang" stop all contact, just like "stop".
- **A Telegram bot.** It's your control panel and a contact channel for prospects. It also tracks Telegram messages that you send yourself.
- **Searches in Russian, Uzbek and English.** `клиника`, `аптека`, `фитнес`, `dorixona`, `klinika` and similar words work with the free OpenStreetMap search.

## What the Telegram bot does, and doesn't do

Telegram doesn't let a bot write to anyone first. Mass messages from a personal account also get that account banned. So:

| | Who writes first | What the bot does |
|---|---|---|
| **Your control panel** | You pair your own chat | Sends you each email waiting for approval with **Approve / Skip** buttons. Also alerts you about replies and new Telegram contacts. Commands: `/today`, `/outbox`, `/tg`, `/draft` |
| **Link in every cold email** | The prospect presses Start | Each email ends with that person's own link. When they press Start, their follow-up emails stop and the bot greets them in their language. Everything they write is forwarded to you. **Reply to the forwarded message** and the bot sends your answer to them. "Стоп" there is an opt-out. |
| **Messages you send yourself** | You, from your own Telegram | For businesses with a phone number, Sellbird writes a short first message in their language, 10 a day by default. The bot shows each one with an **Open chat** button. You send it yourself, then press **Sent**, and later **Replied** or **Meeting**. |
| **Someone opens the bot from your site or a QR code** | They do | Recorded as a new lead, and their messages come to you |

## Setup, in order

```bash
# 1. Install (Python 3.11 or newer)
python3 -m venv .venv && source .venv/bin/activate && pip install -e .

# 2. Your settings (this file is never committed)
cp d1/sellbird.local.example.yaml sellbird.local.yaml
#    open sellbird.local.yaml and fill in every line marked FILL IN

# 3. Keys: copy .env.example to .env and fill in
#    GMAIL_CLIENT_ID / GMAIL_CLIENT_SECRET   (the separate sending domain's Google Workspace)
#    REOON_API_KEY                           (checks addresses; free tier)
#    TELEGRAM_BOT_TOKEN                      (from @BotFather)
cp .env.example .env
sellbird gmail auth

# 4. Your Telegram bot
sellbird telegram pair      # open the link it prints and press Start
sellbird telegram status

# 5. Find businesses (free) and read their websites
sellbird discover --estimate
sellbird discover

# 6. Run. Two terminals, both left open:
sellbird run                # finds people, writes and sends emails (each one waits for your OK)
sellbird telegram run       # the bot
```

The dashboard (`sellbird dashboard`) shows everything as well. Approving there or in Telegram does the same thing.

## Regional distributors (Kazakhstan, Kyrgyzstan, Tajikistan)

OpenStreetMap doesn't list distributors. Use a web search provider (`sellbird discover --providers` shows prices; Serper has a free start) with your own search words:

```bash
sellbird discover --provider serper --term "дистрибьютор медицинских изделий" --city "Алматы;Астана" --estimate
sellbird discover --provider serper --term "медицинское оборудование оптом" --city "Бишкек;Душанбе"
```

## Languages

`writer.language` in `sellbird.local.yaml`:

- `auto` (default): each email in the language of that business's own website
- `ru`, `uz` (Latin), `uz-cyrl` (Cyrillic), `en`: always that language

The opt-out line under each email follows the email's language (`compliance.opt_out_lines`), and so does the Telegram link line (`telegram.link_lines`).

## Limits to know about

- Many businesses in Uzbekistan have no website or publish no email address. Sellbird can't email them, but the bot drafts a Telegram message for each one with a phone number.
- OpenStreetMap coverage in Uzbekistan is partial. Check `sellbird companies` after a first run to see how many businesses it found.
- The bot only works while `sellbird telegram run` is running. When it stops, the links still open the bot, and messages wait in Telegram until it starts again.
