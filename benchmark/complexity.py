"""Reviewed complexity of the extended edition; independent of participant plans."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

FEATURES = ['intents', 'devices', 'graph_depth', 'graph_width', 'ambiguity',
            'temporal_constraints', 'spatial_constraints', 'conflicts']


def levels(nodes, edges):
    predecessors = defaultdict(set)
    for a, b in edges:
        predecessors[b].add(a)
    result = {}
    def visit(node, path):
        if node in path:
            raise ValueError('Cyclic reference dependency graph.')
        if node not in result:
            result[node] = 1 + max((visit(p, path | {node}) for p in predecessors[node]), default=0)
        return result[node]
    for node in nodes:
        visit(node, set())
    return result


def complexity(case, ann=None):
    ann = ann or case['annotation']
    ambiguity = ann['ambiguity']
    if ambiguity not in (0, 1, 2):
        raise ValueError(f"{case['id']}: ambiguity must be 0, 1 or 2.")
    goals = case['reference']['goals']
    active = set(ann['active_intents'])
    edges = [tuple(e) for e in ann['deps'] + ann.get('order', [])
             if e[1] in active and (isinstance(e[0], str) or e[0] in active)]
    helpers = {a for a, _ in edges if isinstance(a, str)}
    graph = levels(active | helpers, edges)
    devices = {target for g in goals if g['id'] in active for target in g['targets']}
    if case['reference'].get('schedules'):
        devices.add('clock_main')
    devices.update({'search': 'search_main', 'clock': 'clock_main', 'calendar': 'calendar_personal'}[h] for h in helpers)
    intents = sum(g['id'] in active and not g.get('implementation_step') for g in goals)
    return dict(zip(FEATURES, [intents, len(devices),
        max(graph.values(), default=1), max(Counter(graph.values()).values(), default=1), ambiguity,
        len(ann['temporal']), len(ann['spatial']), len(ann['conflicts'])]))


def estimate(request, public):
    """Deterministic text heuristic based on the request and public room/device catalogue."""
    aliases = {"light": r"lights?|lighting", "thermostat": r"thermostat|temperature|heat",
               "audio": r"music|speaker|audio|sound", "display": r"tv|display|screen",
               "fridge": r"fridge|refrigerator|inventory", "calendar": r"calendar|appointment|schedule",
               "clock": r"clock|timer|alarm|stopwatch", "search": r"weather|forecast|search"}
    text = request.casefold()
    rooms = {key: room["name"].casefold() for key, room in public["rooms"].items()}
    locations = {key for key, name in rooms.items() if re.search(r'\b' + re.escape(name) + r'\b', text)}
    preferences = public.get("preferences", {})
    clauses = re.split(r'\s+(?:and\s+then|then|otherwise|and(?=\s+(?:set|turn|show|play|start|stop|check|find|add|read|tell|open|close)\b))\s+|[.!?;](?=\s|$)\s*', text)
    clauses = [clause for clause in clauses if clause.strip()]
    edges, targets, polarity = [], set(), defaultdict(set)
    ambiguity = 0
    for index, clause in enumerate(clauses):
        if index and (re.search(r'\b(?:then|before|after|when|using|otherwise)\b', text)
                      and not re.search(r'\b(?:in parallel|independently)\b', text)):
            edges.append((index - 1, index))
        for kind, words in aliases.items():
            if not re.search(r'\b(?:' + words + r')\b', clause):
                continue
            candidates = {key: e for key, e in public["entities"].items() if e["type"] == kind}
            named_rooms = {key for key in locations if rooms[key] in clause}
            if named_rooms and any(e.get("room_id") for e in candidates.values()):
                candidates = {key: e for key, e in candidates.items() if e.get("room_id") in named_rooms}
            if len(candidates) > 1 and not re.search(r'\b(?:all|every|both)\b', clause):
                default = preferences.get("default_devices", {}).get(kind)
                if default in candidates and not named_rooms:
                    candidates = {default: candidates[default]}
                    ambiguity = max(ambiguity, 1)
                else:
                    candidates = {}
                    ambiguity = 2
            targets.update(candidates)
            setting = re.search(r'\b(?:turn|switch)\b.*?\b(on|off)\b', clause)
            if setting:
                for key in candidates:
                    polarity[key].add(setting[1])
    if not targets and clauses:
        ambiguity = 2
    graph = levels(range(len(clauses)), edges)
    temporal = re.findall(r'\b(?:before|after|until|today|tomorrow|tonight|morning|evening|\d+\s+(?:minutes?|hours?)|\d{1,2}:\d{2})\b', text)
    conflicts = sum(len(values) > 1 for values in polarity.values()) if not edges else 0
    return dict(zip(FEATURES, (len(clauses), len(targets), max(graph.values(), default=0),
                              max(Counter(graph.values()).values(), default=0), ambiguity,
                              len(temporal), len(locations), conflicts)))


def load():
    data = json.loads(Path(__file__).with_name('extension_tasks.json').read_text())
    annotations = json.loads(Path(__file__).with_name('complexity_annotations.json').read_text())['cases']
    for case in data['test_cases']: case['annotation']=annotations[case['id']]
    return [(c, c.get('dimension', c['category']), complexity(c)) for c in data['test_cases']]


if __name__ == '__main__':
    rows = load()
    if '--json' in sys.argv:
        print(json.dumps({c['id']: v for c, _, v in rows}, indent=2))
    else:
        print('case,' + ','.join(FEATURES))
        for case, _, vector in rows:
            print(case['id'] + ',' + ','.join(str(vector[f]) for f in FEATURES))
