# RelationMap chart skill

An [Agent Skill](https://agentskills.io) that teaches an AI agent to draft a character relationship chart in [RelationMap](https://relationmap.io)'s JSON format, check it, and hand it over as a link that opens the chart in the free editor. Ask for "a relationship chart of the main characters in *Pride and Prejudice*" and you get a link. Open it, then move people around, recolor them, add pictures, save, share or embed.

No account, no API key, no server. The chart travels inside the link. The bundled script runs offline.

## What it knows

- RelationMap JSON v1.2: characters, relationships, groups, tags, custom color rules.
- Several relationships between the same two people (each is drawn as its own curve), character colors and sizes, relationship colors by label word, family trees with positions.
- Casts of up to 40 characters become a link. Bigger casts become a `.json` file you open with the editor's **Open** button.

The format is documented at [relationmap.io/docs/data-format](https://relationmap.io/docs/data-format/) ([Markdown](https://relationmap.io/docs/data-format.md)). The skill follows that page; when they disagree, the page wins.

## Install

Claude Code (personal skill, available in every project):

```bash
git clone https://github.com/Unibrighter/relationmap-skill.git ~/.claude/skills/relationmap-chart
```

For one project only, clone into `.claude/skills/relationmap-chart` inside it. The folder must be named `relationmap-chart`, the skill's `name`. Other agents that read the Agent Skills format (`SKILL.md`) can use the same folder; check where yours looks for skills.

claude.ai: zip the `relationmap-chart` folder and upload it under Settings, Capabilities, Skills. This needs a plan that supports custom skills and code execution; see [Using Skills in Claude](https://support.claude.com/en/articles/12512180-using-skills-in-claude). There the link is printed in the chat for you to click; use `.json` files for anything long.

## Without installing

In ChatGPT, Gemini or any chat, copy the prompt from [relationmap.io/docs/ai](https://relationmap.io/docs/ai/), fill in your story, and paste the JSON answer into [relationmap.io/edit/?paste=1](https://relationmap.io/edit/?paste=1).

## What's inside

| File | What it is |
| --- | --- |
| `SKILL.md` | The instructions the agent follows: pick the cast, write the JSON, check it, hand it over. |
| `scripts/relationmap_link.py` | Checks a chart and prints the link, or the file path for a big cast. Python 3, standard library only. |
| `examples/` | Two small charts: one plain, one with colors, sizes and several lines between the same two people. |
| `tests/` | An end-to-end check against the live editor (Playwright, Chromium and WebKit), plus two more test charts (8 and 30 characters). |

Try it:

```bash
python3 scripts/relationmap_link.py examples/pride-and-prejudice.json
python3 scripts/relationmap_link.py examples/crew-colors-multiple-lines.json --open
```

Options: `--open` opens the link in your browser, `--check` only checks, `--plain` skips compression, `--source NAME` sets the link's `utm_source`.

## Which editor the link opens

`https://relationmap.io/edit/`, the classic editor. It is the only one that reads `#data=` links; the newer editor at `/edit-next/` does not yet, so the skill does not point there. The link carries `utm_source`, `utm_medium=agent` and `utm_campaign=relationmap-skill` so the site can tell skill visitors from others. Nothing else is sent: the chart sits after the `#` and never reaches a server.

## Check that it still works

```bash
pip install playwright && playwright install chromium webkit
python3 tests/e2e_open_link.py
```

It opens each test chart through the live editor and checks the number of characters and relationships, colors, sizes, curves and console errors. It never signs in or saves, and it blocks analytics requests.

## License

MIT
