"""Partial §16–17 vocabulary annotations on candidate fields."""
import re

# Selected vocabulary only. User-defined names and suffixes remain unresolved.
NOUNS = frozenset(("COMMON", "COMPLEX SIGNAL", "AC SIGNAL", "DC SIGNAL",
                   "AM SIGNAL", "AMBIENT CONDITIONS", "DISPLACEMENT"))
MODIFIERS = frozenset(("AC-COMP", "AC-COMP-FREQ", "AGE-RATE", "ALT",
                       "ALT-RATE", "AM-COMP", "AM-SHIFT", "ATMOS",
                       "ATTEN", "BANDWIDTH", "BIT-RATE", "CAP"))
_WORD = re.compile(r"'(?:[^']|'')*'|[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*")
_CANDIDATES = {"single_action_field_candidate", "multiple_action_field_candidate",
               "digital_field_candidate", "databus_field_candidate",
               "signal_field_candidate", "complex_field_candidate"}


def annotate_vocabulary(nodes, source, positions, add):
    """Annotate known words without resolving names or validating field syntax."""
    after = {}
    for node in list(nodes):
        if node["kind"] not in _CANDIDATES:
            continue
        start = node["span"]["start"]["offset"]
        end = node["span"]["end"]["offset"]
        words = list(_WORD.finditer(source, start, end))
        children = []
        i = 0
        while i < len(words):
            word = words[i][0]
            stop = words[i].end()
            if word.startswith("'"):
                i += 1
                continue
            if i + 1 < len(words):
                pair = word + " " + words[i+1][0]
                if pair in NOUNS and source[stop:words[i+1].start()].isspace():
                    word = pair
                    i += 1
                    stop = words[i].end()
            kind = ("noun_candidate" if word in NOUNS else
                    "modifier_candidate" if word in MODIFIERS else None)
            if kind:
                child = add(node["id"] + "-vocab-" + str(len(children)), node["id"],
                            kind, word, positions.span(words[i].end() - len(word)
                            if " " not in word else words[i-1].start(), stop),
                            "vocabulary", "candidate_vocabulary",
                            fields={"recognition": "selected_vocabulary"})
                nodes.pop()
                children.append(child)
            i += 1
        after[node["id"]] = children
    ordered = []
    for node in nodes:
        ordered.append(node)
        ordered.extend(after.get(node["id"], ()))
    nodes[:] = ordered
