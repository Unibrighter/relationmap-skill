#!/usr/bin/env python3
"""Check a RelationMap chart (JSON v1.2) and turn it into a link that opens it in the editor.

    python3 relationmap_link.py chart.json            # check, then print the link (or the file path if the chart is too big for a link)
    python3 relationmap_link.py chart.json --open     # same, and open the link in the default browser
    python3 relationmap_link.py chart.json --check    # check only
    python3 relationmap_link.py chart.json --plain    # link without compression (for browsers older than Safari 16.4)
    python3 relationmap_link.py chart.json --source cursor   # utm_source of the link (default: agent-skill)
    cat chart.json | python3 relationmap_link.py -

stdout carries exactly one line: the link, or, for a chart over MAXIMUM_LINK_CHARACTERS people, the path of the
JSON file to hand to the user. stderr starts with LINK or FILE so you can tell which. Errors stop with exit code 1.
Warnings and notes are printed and the link is still made.
The format: https://relationmap.io/docs/data-format.md   How the link works: https://relationmap.io/docs/ai.md
Python 3 standard library only.
"""
import base64
import json
import os
import re
import sys
import urllib.parse
import webbrowser
import zlib

# Only the classic editor reads #data= links. The new editor at /edit-next/ ignores them (checked 2026-12-07).
EDITOR = "https://relationmap.io/edit/"
UTM_MEDIUM = "agent"
UTM_CAMPAIGN = "relationmap-skill"
DEFAULT_SOURCE = "agent-skill"
MAXIMUM_CHART_BYTES = 1024 * 1024  # the editor opens at most 1 MB of chart data from a link, counted after unpacking
MAXIMUM_CHARACTERS_FOR_LINK = 40   # above this the chart is handed over as a .json file
AVATAR_STYLES = ("initials", "notionists", "lorelei", "open-peeps", "pixel-art", "thumbs")
KNOWN_TOP_LEVEL_KEYS = ("meta", "nodes", "edges", "groups", "tags", "customColorRules")
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")

# The editor's own word lists (public/edit/js/config.js COLOR_RULES), used only to say which labels will be gray.
LABEL_COLOR_PATTERNS = re.compile(
    r"爱|恋|喜欢|暗恋|夫妻|情人|嫁|娶|CP|love|crush|marry|wife|husband"
    r"|恨|仇|敌|害|杀|背叛|嫉妒|陷害|hate|enemy|betray|kill|jealous|sworn|nemesis|eliminate"
    r"|父|母|兄|弟|姐|妹|子|女|祖|孙|叔|姑|亲|family|father|mother|brother|sister|son|daughter|parent|sibling"
    r"|友|闺蜜|知己|伙伴|战友|朋友|同窗|同学|friend|buddy|comrade|pal|bond"
    r"|主|仆|侍|下属|上司|师|徒|臣|master|servant|mentor|student|subordinate|follower|admire"
    r"|盟|党|搭档|合作|同盟|结义|ally|partner|alliance"
    r"|rival|竞争|对手|宿敌",
    re.IGNORECASE,
)


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def check(chart):
    """Returns (errors, warnings, notes). Errors stop the link; warnings and notes don't."""
    errors, warnings, notes = [], [], []
    if not isinstance(chart, dict):
        return ["The top level must be an object with a \"nodes\" list."], warnings, notes
    nodes = chart.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return ["\"nodes\" must be a list with at least one character."], warnings, notes

    unknown_keys = [key for key in chart if key not in KNOWN_TOP_LEVEL_KEYS]
    if unknown_keys:
        warnings.append(f"Unknown top-level keys {unknown_keys} are dropped when the editor saves. Remove them.")

    ids = set()
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            errors.append(f"nodes[{index}] is not an object.")
            continue
        if "id" not in node:
            warnings.append(f"nodes[{index}] has no \"id\"; the editor will call it \"n{index}\", and no relationship can point to it reliably.")
        node_id = str(node.get("id", f"n{index}"))
        if node_id in ids:
            errors.append(f"Two characters share the id \"{node_id}\"; the editor keeps only the first.")
        ids.add(node_id)
        if not isinstance(node.get("name"), str) or not node["name"].strip():
            errors.append(f"Character \"{node_id}\" has no \"name\".")
        if node.get("avatar"):
            warnings.append(f"Character \"{node_id}\" has an \"avatar\". Image links written by an AI often don't load; leave pictures out.")
        subtitle = node.get("subtitle")
        if isinstance(subtitle, str) and len(subtitle) > 30:
            warnings.append(f"Character \"{node_id}\": the subtitle is {len(subtitle)} characters. It is drawn on one line and never wrapped; keep it to 30 or fewer and move the rest to \"description\".")
        if "color" in node and not (isinstance(node["color"], str) and HEX_COLOR.match(node["color"])):
            warnings.append(f"Character \"{node_id}\": \"color\" should be \"#RRGGBB\".")
        if "radius" in node and not (is_number(node["radius"]) and 12 <= node["radius"] <= 60):
            warnings.append(f"Character \"{node_id}\": \"radius\" should be a number from 12 to 60.")

    with_position = [node for node in nodes if isinstance(node, dict) and "position" in node]
    if 0 < len(with_position) < len(nodes):
        warnings.append(f"{len(with_position)} of {len(nodes)} characters have a \"position\". Give it to every character or to none.")
    for index, node in enumerate(with_position):
        position = node["position"]
        if not (isinstance(position, dict) and is_number(position.get("x")) and is_number(position.get("y"))):
            warnings.append(f"Character \"{node.get('id')}\": \"position\" must be {{\"x\": number, \"y\": number}}.")
    placed = [node for node in with_position if isinstance(node["position"], dict)
              and is_number(node["position"].get("x")) and is_number(node["position"].get("y"))]
    crowded = 0
    for first_index, first in enumerate(placed):
        for second in placed[first_index + 1:]:
            same_row = abs(first["position"]["y"] - second["position"]["y"]) < 100
            if same_row and abs(first["position"]["x"] - second["position"]["x"]) < 150:
                crowded += 1
    if crowded:
        warnings.append(f"{crowded} pair(s) of characters sit closer than 150 px in a row; their names will run together. Space a row's characters at least 150 px apart.")

    defined = {}
    for kind in ("groups", "tags"):
        definitions = chart.get(kind, [])
        if not isinstance(definitions, list):
            errors.append(f"\"{kind}\" must be a list.")
            definitions = []
        defined[kind] = set()
        for item in definitions:
            if not isinstance(item, dict) or item.get("id") is None or item.get("name") is None:
                errors.append(f"Every entry in \"{kind}\" needs an \"id\" and a \"name\": {json.dumps(item, ensure_ascii=False)[:80]}")
                continue
            defined[kind].add(str(item["id"]))
            if not item.get("color"):
                warnings.append(f"{kind[:-1].capitalize()} \"{item['name']}\" has no \"color\"; it will be drawn without one.")
        for node in nodes:
            if isinstance(node, dict):
                for reference in node.get(kind, []) or []:
                    if str(reference) not in defined[kind]:
                        errors.append(f"Character \"{node.get('id')}\" lists {kind[:-1]} \"{reference}\", which is not defined in \"{kind}\".")

    custom_keywords = []
    rules = chart.get("customColorRules", [])
    if not isinstance(rules, list):
        errors.append("\"customColorRules\" must be a list.")
        rules = []
    for rule in rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("keyword"), str) or not rule["keyword"].strip() or not rule.get("color"):
            warnings.append(f"A customColorRules entry needs a \"keyword\" and a \"color\", or it is skipped: {json.dumps(rule, ensure_ascii=False)[:80]}")
            continue
        custom_keywords.append(rule["keyword"].strip().lower())

    edges = chart.get("edges", [])
    if not isinstance(edges, list):
        errors.append("\"edges\" must be a list.")
        edges = []
    edge_ids = set()
    seen_edges = set()
    gray_labels = set()
    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            errors.append(f"edges[{index}] is not an object.")
            continue
        for end in ("source", "target"):
            if str(edge.get(end)) not in ids:
                errors.append(f"edges[{index}] \"{end}\" is \"{edge.get(end)}\", which is not a character id. Use ids, not names.")
        if str(edge.get("source")) == str(edge.get("target")):
            warnings.append(f"edges[{index}] connects \"{edge.get('source')}\" to itself.")
        if "id" in edge:
            if str(edge["id"]) in edge_ids:
                errors.append(f"Two relationships share the id \"{edge['id']}\".")
            edge_ids.add(str(edge["id"]))
        if "bidirectional" in edge and not isinstance(edge["bidirectional"], bool):
            errors.append(f"edges[{index}] \"bidirectional\" must be true or false.")
        signature = (str(edge.get("source")), str(edge.get("target")), str(edge.get("label", "")).strip().lower())
        if signature in seen_edges:
            warnings.append(f"edges[{index}] repeats an earlier edge ({signature[0]} -> {signature[1]}, \"{signature[2]}\"). Every edge is drawn, so the line appears twice.")
        seen_edges.add(signature)
        label = edge.get("label")
        if isinstance(label, str) and label.strip() and not edge.get("color"):
            lowered = label.strip().lower()
            covered = lowered in custom_keywords or any(keyword in lowered for keyword in custom_keywords)
            if not covered and not LABEL_COLOR_PATTERNS.search(label):
                gray_labels.add(label)
    if gray_labels:
        notes.append("These labels match no color word and will be drawn gray: "
                     + ", ".join(f"\"{label}\"" for label in sorted(gray_labels))
                     + ". Fine if intended; otherwise use a color word, set \"color\" on the edge, or add a customColorRules entry.")

    meta = chart.get("meta", {})
    if meta is not None and not isinstance(meta, dict):
        errors.append("\"meta\" must be an object.")
        meta = {}
    meta = meta or {}
    if meta.get("version") not in (None, "1.2"):
        warnings.append("Write \"1.2\" as meta.version.")
    for key in ("visibility", "license", "generator", "created_at", "autosaved_at"):
        if key in meta:
            warnings.append(f"meta.{key} is written by the editor itself; leave it out (a link never sets visibility or license).")
    if isinstance(meta.get("title"), str) and len(meta["title"]) > 80:
        warnings.append("meta.title is saved up to 80 characters.")
    if isinstance(meta.get("subtitle"), str) and len(meta["subtitle"]) > 120:
        warnings.append("meta.subtitle is saved up to 120 characters.")
    settings = meta.get("settings")
    if settings is not None:
        if not isinstance(settings, dict):
            errors.append("meta.settings must be an object.")
        else:
            if "nodeRadius" in settings and not (is_number(settings["nodeRadius"]) and 16 <= settings["nodeRadius"] <= 56):
                warnings.append("meta.settings.nodeRadius should be a number from 16 to 56 (default 30).")
            if "avatarStyle" in settings and settings["avatarStyle"] not in AVATAR_STYLES:
                warnings.append(f"meta.settings.avatarStyle must be one of {', '.join(AVATAR_STYLES)}; anything else is ignored.")

    if len(nodes) > MAXIMUM_CHARACTERS_FOR_LINK:
        warnings.append(f"{len(nodes)} characters. It opens, but more than {MAXIMUM_CHARACTERS_FOR_LINK} gets crowded and the link gets long; consider one chart per family, faction or season.")
    return errors, warnings, notes


def make_link(chart, plain=False, source=DEFAULT_SOURCE):
    data = json.dumps(chart, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(data) > MAXIMUM_CHART_BYTES:
        raise ValueError(f"The chart is {len(data):,} bytes; a link opens at most {MAXIMUM_CHART_BYTES:,}.")
    packed = data if plain else zlib.compress(data, 9)
    query = urllib.parse.urlencode({"utm_source": source, "utm_medium": UTM_MEDIUM, "utm_campaign": UTM_CAMPAIGN})
    return f"{EDITOR}?{query}#data=" + base64.urlsafe_b64encode(packed).decode("ascii").rstrip("=")


def option_value(arguments, name, default):
    if name in arguments:
        position = arguments.index(name)
        if position + 1 < len(arguments):
            return arguments[position + 1]
    return default


def main(arguments):
    value_options = ("--source",)
    skipped = {arguments.index(name) + 1 for name in value_options if name in arguments}
    paths = [argument for index, argument in enumerate(arguments) if (not argument.startswith("--") or argument == "-") and index not in skipped]
    if len(paths) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    source = sys.stdin if paths[0] == "-" else open(paths[0], encoding="utf-8")
    try:
        chart = json.load(source)
    except json.JSONDecodeError as error:
        print(f"ERROR  Not valid JSON: {error}", file=sys.stderr)
        return 1
    errors, warnings, notes = check(chart)
    for note in notes:
        print(f"NOTE   {note}", file=sys.stderr)
    for warning in warnings:
        print(f"WARN   {warning}", file=sys.stderr)
    for error in errors:
        print(f"ERROR  {error}", file=sys.stderr)
    if errors:
        return 1
    count = lambda key: len(chart.get(key) or [])
    print(f"OK     {count('nodes')} characters, {count('edges')} relationships, {count('groups')} groups, {count('tags')} tags", file=sys.stderr)
    if "--check" in arguments:
        return 0

    if count("nodes") > MAXIMUM_CHARACTERS_FOR_LINK:
        if paths[0] == "-":
            print("ERROR  Too many characters for a link, and the chart came from stdin; save the JSON to a file first.", file=sys.stderr)
            return 1
        print(f"FILE   {count('nodes')} characters is more than {MAXIMUM_CHARACTERS_FOR_LINK}: too long for a link. Give the user this .json file; "
              "they open it with Open in the editor at https://relationmap.io/edit/ (or drag it onto the canvas).", file=sys.stderr)
        print(os.path.abspath(paths[0]))
        return 0

    try:
        link = make_link(chart, plain="--plain" in arguments, source=option_value(arguments, "--source", DEFAULT_SOURCE))
    except ValueError as error:
        print(f"ERROR  {error} Save it as a .json file instead; the user opens it with Open in the editor.", file=sys.stderr)
        return 1
    print(f"LINK   {len(link):,} characters", file=sys.stderr)
    print(link)
    if "--open" in arguments:
        webbrowser.open(link)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
