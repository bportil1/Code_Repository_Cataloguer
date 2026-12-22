"""Partial §14 field-family annotations over source-anchored candidate fields."""
import re

# Prefixes identify candidate families only. Full subfield grammars are pending.
_FAMILIES = {
    "COMPONENT": "component_field",
    "STROBE-TO-EVENT": "strobe_field",
    "SYNC": "sync_subfield",
    "TRANS-ZERO": "digital_subfield",
    "TRANS-SYNC": "digital_subfield",
    "TRANS-ONE": "digital_subfield",
    "TRANS-PERIOD": "digital_subfield",
    "TYPE": "digital_subfield",
    "PULSE-CLASS": "digital_subfield",
    "VALUE": "digital_subfield",
    "VOLTAGE-ONE": "digital_subfield",
    "VOLTAGE-ZERO": "digital_subfield",
    "VOLTAGE-QUIES": "digital_subfield",
    "CURRENT-ONE": "digital_subfield",
    "CURRENT-ZERO": "digital_subfield",
    "CURRENT-QUIES": "digital_subfield",
    "NOM": "evaluation_field",
    "UL": "evaluation_field",
    "LL": "evaluation_field",
    "EQ": "evaluation_field", "NE": "evaluation_field",
    "GT": "evaluation_field", "LT": "evaluation_field",
    "GE": "evaluation_field", "LE": "evaluation_field",
    "LIMIT-TO": "real_limit_subfield",
    "RANGE": "real_range_subfield",
    "MAX-TIME": "max_time_field",
}
_CANDIDATES = {"single_action_field_candidate", "multiple_action_field_candidate",
               "digital_field_candidate", "databus_field_candidate",
               "signal_field_candidate", "complex_field_candidate"}
_PREFIX = re.compile(r"\s*([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*)\b")


def annotate_fields(nodes, source, positions, add):
    """Add a family child without changing the original candidate identity."""
    after = {}
    for node in list(nodes):
        if node["kind"] not in _CANDIDATES:
            continue
        start = node["span"]["start"]["offset"]
        end = node["span"]["end"]["offset"]
        match = _PREFIX.match(source, start, end)
        if not match or match[1] not in _FAMILIES:
            continue
        child = add(node["id"] + "-field-family", node["id"], _FAMILIES[match[1]],
                    match[1], positions.span(match.start(1), end), "family",
                    "candidate_family", fields={"prefix": match[1], "recognition": "prefix_only"})
        nodes.pop()
        after[node["id"]] = child
    ordered = []
    for node in nodes:
        ordered.append(node)
        if node["id"] in after:
            ordered.append(after[node["id"]])
    nodes[:] = ordered
