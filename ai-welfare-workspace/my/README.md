# my/: your own files

Everything here belongs to you. Updating the workspace (`python3 scripts/update.py`, or downloading a new version) never changes
this folder, so put your own choices here rather than editing `CLAUDE.md` or the ethics files directly.

| File | What it is | Created by |
|---|---|---|
| `profile.md` | Your cause area, who you are, your budget and creativity preferences, anything Claude should always know. `CLAUDE.md` reads it every session. | `setup.py`, Claude on your first session, or Claude from your imported chats |
| `ETHICS_SHORT.md` (optional) | Your own ethical views. They come first everywhere; the default `ETHICS_SHORT.md` (the creator's) fills in where yours are silent or unsure, unless your file says `Default ethics: reference only` (only the default's survey of other frameworks) or, once your own files are complete, `Default ethics: none` (the default isn't used at all). | You, the `/my-ethics` skill, or Claude from your imported chats (`/import-context`) |
| `ETHICS_FULL.md` (optional) | The long version, if you want one. Works the same way with the default `ETHICS_FULL.md`. | You |
| `voice-style.md` (optional) | How you write things that go out under your name (greetings, sign-offs, tone, words you avoid). `/plain-prose` follows it. | You, or Claude from your imported chats (`/import-context`) |
| `techwatch.md` | Your limits for tech watch: money, platforms, privacy, what never to propose. | `setup.py` |
| `imports/` | Notes and memory you brought in from other AI tools, waiting for `/import-context` (then moved to `imports/done/`). | `setup.py`, or you |
| `notify.json` | Phone notifications (ntfy): on or off, your private topic name, and how many days apart follow-up briefs come. | `setup.py`, or `scripts/notify.py --setup` |

Claude may edit files here only after you approve it at a permission prompt. Nothing in `my/` is uploaded
anywhere unless you put it in a public repository yourself (it's gitignored).
