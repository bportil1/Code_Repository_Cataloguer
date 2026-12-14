"""Directed traversal of retained evidence, never inferred bindings or execution.

File projection uses only explicit cross-file dependency candidates. Node
projection uses exact graph identities (including their provider namespace).
Cycles are strongly connected components, not enumerated simple cycles.
"""
from collections import defaultdict, deque

SCHEMA = 'code-analyzer.relationship-traversal@1'


def traverse(records, *, level, operation, seed=None, target=None,
             direction='outgoing', depth=None, limit=100, offset=0):
    if level not in ('node', 'file') or operation not in ('neighborhood', 'path', 'cycles'):
        raise ValueError('Invalid relationship traversal level or operation')
    if direction not in ('outgoing', 'incoming', 'both'):
        raise ValueError('Invalid traversal direction')
    if operation != 'neighborhood' and (direction != 'outgoing' or depth is not None):
        raise ValueError('Direction and depth apply only to neighborhoods')
    if depth is not None and (type(depth) is not int or depth < 0):
        raise ValueError('Depth must be a nonnegative integer or null')
    if operation == 'cycles':
        if seed is not None or target is not None:
            raise ValueError('Cycle detection does not take endpoints')
    elif not isinstance(seed, str) or not seed or (operation == 'path' and (not isinstance(target, str) or not target)):
        raise ValueError('Traversal requires nonempty endpoint identities')
    elif operation == 'neighborhood' and target is not None:
        raise ValueError('Target is only supported for a path')
    if type(limit) is not int or limit < 1 or type(offset) is not int or offset < 0:
        raise ValueError('Invalid result page')

    links, outgoing, incoming = [], defaultdict(list), defaultdict(list)
    key = 'path' if level == 'file' else 'graph_node_id'
    # Input order is deterministic (index orders by relationship identity).
    # Parallel links and alternatives remain independent occurrences.
    for record in records:
        if level == 'file' and 'cross_file_dependency_candidate' not in record['facets']:
            continue
        source = record['source']
        for ordinal, endpoint in enumerate(record['targets']):
            a, b = source[key], endpoint[key]
            if level == 'file' and a == b:
                continue
            link = {'relationship_id': record['id'], 'target_ordinal': ordinal,
                    'from': a, 'to': b, 'kind': record['kind'], 'status': record['status'],
                    'facets': record['facets'], 'basis': record['basis'],
                    'semantic_status': record['semantic_status'],
                    'execution_observed': record['execution_observed'],
                    'source': source, 'target': endpoint}
            i = len(links)
            links.append(link); outgoing[a].append(i); incoming[b].append(i)
    vertices = set(outgoing) | set(incoming)
    result = {'schema': SCHEMA, 'level': level, 'operation': operation,
              'direction': direction, 'depth': depth, 'seed': seed, 'target': target,
              'graph_node_count': len(vertices), 'graph_link_count': len(links),
              'limitations': ['Traversal follows recorded evidence links, not verified runtime paths.',
                              'Alternatives are independent candidates; a path need not be jointly feasible.',
                              'File traversal uses only explicit cross-file dependency candidates.',
                              'Targetless occurrences have no traversable link; use relationship lookup.']}
    if operation == 'cycles':
        # Iterative Kosaraju: handles long chains without Python recursion.
        seen, order = set(), []
        for start in sorted(vertices):
            if start in seen:
                continue
            seen.add(start)
            stack = [(start, iter(outgoing[start]))]
            while stack:
                node, edges = stack[-1]
                i = next(edges, None)
                if i is None:
                    order.append(node); stack.pop(); continue
                other = links[i]['to']
                if other not in seen:
                    seen.add(other); stack.append((other, iter(outgoing[other])))
        seen, items = set(), []
        for start in reversed(order):
            if start in seen:
                continue
            members, stack = [], [start]
            seen.add(start)
            while stack:
                node = stack.pop(); members.append(node)
                for i in incoming[node]:
                    other = links[i]['from']
                    if other not in seen:
                        seen.add(other); stack.append(other)
            member_set = set(members)
            count = sum(links[i]['to'] in member_set for n in members for i in outgoing[n])
            if len(members) > 1 or count:
                items.append({'members': sorted(members), 'internal_link_count': count})
        items.sort(key=lambda component: component['members'])
        result['cycle_component_count'] = len(items)
        result['cyclic_node_count'] = sum(len(c['members']) for c in items)
    else:
        distances, previous = {seed: 0}, {}
        queue, visited_links = deque([seed]), set()
        while queue:
            node = queue.popleft()
            if operation == 'path' and node == target:
                break
            if depth is not None and distances[node] >= depth:
                continue
            steps = []
            if direction != 'incoming':
                steps.extend((i, links[i]['to']) for i in outgoing[node])
            if direction != 'outgoing':
                steps.extend((i, links[i]['from']) for i in incoming[node])
            for i, other in steps:
                visited_links.add(i)
                if other not in distances:
                    distances[other] = distances[node] + 1
                    previous[other] = (node, i)
                    queue.append(other)
        if operation == 'path':
            found = target in distances
            route = []
            if found:
                node = target
                while node != seed:
                    node, i = previous[node]; route.append(i)
            items = [links[i] for i in reversed(route)]
            result.update(found=found, distance=distances.get(target))
        else:
            items = [links[i] for i in sorted(visited_links)]
            result['reached_node_count'] = len(distances)
            result['furthest_depth'] = max(distances.values())
    result.update(total=len(items), limit=limit, offset=offset, items=items[offset:offset + limit])
    return result
