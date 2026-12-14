"""Explicit ATLAS candidate control-flow conventions, never a dialect certificate."""
from dataclasses import dataclass


def _phrase(value):
    if not isinstance(value, str) or not value.split() or not all(w.isidentifier() for w in value.split()):
        raise ValueError('Control flow heads must be identifier phrases')
    return ' '.join(value.upper().split())


def _rules(raw, allowed):
    if not isinstance(raw, list):
        raise ValueError('Control flow rules must be arrays of head/role objects')
    result = {}
    for rule in raw:
        if not isinstance(rule, dict) or set(rule) != {'head', 'role'} or rule['role'] not in allowed:
            raise ValueError('Invalid control flow head/role rule')
        head = _phrase(rule['head'])
        if head in result:
            raise ValueError('Duplicate control flow head')
        result[head] = rule['role']
    return tuple(sorted(result.items()))


@dataclass(frozen=True)
class FlowConfig:
    blocks: tuple = ()
    statements: tuple = ()
    else_head: str = 'ELSE'

    def to_dict(self):
        return {'blocks': [{'head': h, 'role': r} for h, r in self.blocks],
                'statements': [{'head': h, 'role': r} for h, r in self.statements],
                'else_head': self.else_head}


def flow_config_from_dict(raw, block_rules):
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) - {'blocks', 'statements', 'else_head'}:
        raise ValueError('control_flow must contain supported candidate rules')
    blocks = _rules(raw.get('blocks', []), ('sequence', 'condition', 'loop', 'region'))
    statements = _rules(raw.get('statements', []), ('fallthrough', 'return', 'break', 'continue', 'jump', 'label'))
    else_head = _phrase(raw.get('else_head', 'ELSE'))
    openers = {r.opener for r in block_rules}
    boundaries = openers | {r.closer for r in block_rules}
    if not {h for h, _ in blocks} <= openers:
        raise ValueError('Control flow block heads require corresponding block_rules openers')
    if else_head in boundaries or else_head in dict(statements) or boundaries & dict(statements).keys():
        raise ValueError('Control flow statement, else and block heads must not overlap')
    return FlowConfig(blocks, statements, else_head)
