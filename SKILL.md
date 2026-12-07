---
name: relationmap-chart
description: Draft a character relationship chart for a novel, TV series, film, game, anime, tabletop campaign or the user's own story in RelationMap's JSON format, check it, and hand it over as a link that opens the chart in the free editor at relationmap.io (or as a .json file for big casts). Use when the user asks for a character relationship chart, relationship map or diagram, a "who's who" or family tree of a cast, or a chart of how characters are connected that they can edit and share.
license: MIT
compatibility: Needs Python 3 to run the bundled script (no network, standard library only). Without code execution, the user pastes the JSON into the editor instead.
---

# RelationMap chart

Turn a cast into a chart the user can open, edit and share at relationmap.io. No account, no API key: the chart travels inside a link, or as a .json file.

Format reference (read it when this page is not enough; don't use fields that aren't documented there): https://relationmap.io/docs/data-format.md. Prompts and link details: https://relationmap.io/docs/ai.md.

## 1. Pick the cast

- 10 to 40 characters and up to about 80 relationships per chart. For a bigger story, make one chart per family, faction or season and say so.
- Write names the way the story does. Draw only relationships the story states; a wrong line is the first thing fans notice.

## 2. Write the JSON

```json
{
  "meta": { "title": "Pride and Prejudice characters", "version": "1.2" },
  "nodes": [
    { "id": "elizabeth", "name": "Elizabeth Bennet", "subtitle": "Second Bennet daughter", "groups": ["bennets"] },
    { "id": "darcy", "name": "Fitzwilliam Darcy", "subtitle": "Master of Pemberley", "color": "#0984E3", "radius": 38 },
    { "id": "jane", "name": "Jane Bennet", "subtitle": "Eldest Bennet daughter", "groups": ["bennets"] }
  ],
  "edges": [
    { "id": "e1", "source": "darcy", "target": "elizabeth", "label": "in love with" },
    { "id": "e2", "source": "darcy", "target": "elizabeth", "label": "proposes to" },
    { "id": "e3", "source": "jane", "target": "elizabeth", "label": "sisters", "bidirectional": true }
  ],
  "groups": [{ "id": "bennets", "name": "The Bennets", "color": "#00B894" }]
}
```

- Every node has a unique short `id` and a `name`. `source` and `target` are ids, never names.
- A label reads from source to target: `darcy -> elizabeth, "in love with"`. A noun reads "source is target's label": `mr-bennet -> elizabeth, "father"`. `"bidirectional": true` only for labels that read both ways ("sisters", "friends"); it alone draws the second arrow.
- The same two people can have several relationships: write one edge for each, with its own label. Each is drawn as its own curve with its own label (since 2026-11-28). Don't merge them into one label. A dozen or more edges between one pair get crowded.
- The label picks the line color by keyword (love, enemy, father, friend, mentor, ally, rival and kin). Some common words stay gray: married, spouse, uncle, cousin, teacher, boss, enemies, allies. For those, use a color word, set `"color": "#RRGGBB"` on the edge, or add `"customColorRules": [{ "keyword": "cousin", "color": "#66BB6A" }]`. The script lists labels that will be gray.
- Optional per person: `"color": "#RRGGBB"` (circle color; default is a palette by position) and `"radius"` 12 to 60 (size; use it to make the lead bigger). Whole-chart size: `"meta": { "settings": { "nodeRadius": 30 } }`, 16 to 56. Pick colors on purpose (one per faction works well); initials are always white, so avoid very light colors.
- `subtitle`: 30 characters or fewer (drawn on one line, never wrapped). Longer notes go in `description`, which shows when the user clicks the person.
- Groups and tags are defined once (`id`, `name`, `color`) and referenced by id from `nodes[].groups` / `nodes[].tags`.
- Leave out `avatar` (AI-written image links rarely load), `position` (the editor lays the chart out) and `meta.visibility` / `license` / `generator`. Optional faces instead of initials: `"meta": { "settings": { "avatarStyle": "notionists" } }` (also `lorelei`, `open-peeps`, `pixel-art`, `thumbs`).

### Family trees

- One edge from each parent to each child, labeled "father" or "mother". One edge per marriage, husband to wife, labeled "husband", no `bidirectional`. No sibling edges when the parents are in the chart.
- Give every node a `position` (`{"x": 0, "y": 0}`, pixels, y grows downward): one generation per row, oldest at the top, rows 200 apart, people in a row at least 150 apart, spouses side by side. Never give positions to only some nodes.
- Gray family words (uncle, aunt, cousin, nephew, niece, married) need `customColorRules`.
- Expect 1.5 to 2 times as many edges as people. Split a big family into branches.

## 3. Check it and make the link

Save the JSON to a file, then run the script in this skill's `scripts/` folder (Python 3, standard library only, no network):

```bash
python3 <this skill's folder>/scripts/relationmap_link.py chart.json --open
```

- stdout is one line: the link, or (more than 40 characters) the path of the .json file. stderr starts with `LINK` or `FILE`, plus `ERROR`, `WARN` and `NOTE` lines. Fix every ERROR and run again; read WARN lines, they are real problems.
- `--open` also opens the link in the user's browser: use it when you are running on the user's own machine. Leave it off in a sandbox. `--check` only checks. `--source cursor` (or any short name) changes the `utm_source` of the link. `--plain` skips compression (links three to five times longer).
- Don't edit the link: the script builds it, and one wrong character breaks it.

## 4. Hand it over

- Give the link exactly as printed, with one line on what is in it ("11 characters, 13 relationships, 2 groups"). If the chat cut the link short or you can't be sure it is intact, give the JSON file as well.
- Over 40 characters the script gives a file instead of a link. Give the user that file and say: open https://relationmap.io/edit/, press **Open** in the menu and pick it (or drag it onto the canvas).
- The chart opens in the user's browser only; it is saved to their account only if they save it. If their editor already holds a chart, it asks before replacing it.
- No way to run code: give the JSON in one ```json block and tell the user to paste it at https://relationmap.io/edit/?paste=1 and press **Apply**.

## Limits

- The link opens in the classic editor at `/edit/`, the only one that reads `#data=` links. It has a "Try the new editor" button inside.
- A link carries up to 1 MB of chart data after unpacking; a 40-person chart without pictures makes a link of about 3,000 to 4,000 characters.
- Compressed links need Chrome 80, Firefox 113, Safari 16.4 or newer.
