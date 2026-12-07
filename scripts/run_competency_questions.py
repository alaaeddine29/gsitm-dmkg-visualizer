"""Execute six SPARQL competency questions and verify deterministic fixtures."""
from pathlib import Path
import csv
import json
import time
from rdflib import Graph, Namespace, RDF, Variable
import rdflib

ROOT = Path(__file__).resolve().parents[1]
DM = Namespace('https://w3id.org/dmkg-demo/vocab#')
RDF_DIR = ROOT / 'results' / 'rdf'
OUT = ROOT / 'results' / 'sparql'
QUERIES = ROOT / 'queries'


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def query_text(cq, params=None):
    text = (QUERIES / f'{cq}.rq').read_text(encoding='utf-8')
    if params is not None:
        lines = text.splitlines()
        matches = [i for i, line in enumerate(lines) if '# @params' in line]
        require(len(matches) == 1, f'{cq}: missing parameter marker')
        i = matches[0]
        prefix = lines[i].split('{', 1)[0]
        values = ' '.join(json.dumps(x) if isinstance(x, str) else str(x) for x in params)
        lines[i] = f'{prefix}{{ ({values}) }} # @params'
        text = '\n'.join(lines) + '\n'
    return text


EXPECTED_COLUMNS = {
    'CQ1': ('artwork', 'room', 'from', 'to'),
    'CQ2': ('visitor', 'room', 'phase', 'from', 'to'),
    'CQ3': ('room', 'edge', 'source', 'target', 'from', 'to'),
    'CQ4': ('visitor', 'room', 'classification'),
    'CQ5': ('visitor', 'exhibition', 'artwork', 'room'),
    'CQ6': ('change', 'subject', 'relation', 'object'),
}
OPTIONAL_COLUMNS = {'CQ3': {'edge', 'source', 'target'}}


def run(graph, text, cq=None):
    start = time.perf_counter()
    result = graph.query(text)
    require(result.type == 'SELECT', f'{cq}: expected SELECT, got {result.type}')
    projected = [str(x) for x in (result.vars or [])]
    columns = list(EXPECTED_COLUMNS[cq]) if cq else projected
    require(len(projected) == len(columns) and set(projected) == set(columns),
            f'{cq}: unexpected SELECT columns; expected {columns}, got {projected}. '
            f'Check {QUERIES / (str(cq) + ".rq")} and RDFLib {rdflib.__version__}.')
    # Read each value by its RDFLib Variable rather than its tuple position.
    rows = []
    for binding in result.bindings:
        # RDFLib may emit an empty binding for GROUP BY over no matches.
        # Its public Result iterator also excludes such empty bindings.
        if not binding and cq == "CQ4":
            continue
        row = {}
        for column in columns:
            value = binding.get(Variable(column))
            require(value is not None or column in OPTIONAL_COLUMNS.get(cq, set()) or cq is None,
                    f'{cq}: unbound required variable ?{column}; binding={binding!r}')
            row[column] = None if value is None else value.toPython()
        rows.append(row)
    elapsed_ms = (time.perf_counter() - start) * 1000
    return columns, rows, elapsed_ms


def tuples(rows, *columns):
    return {tuple(row[c] for c in columns) for row in rows}


def equal(actual, expected):
    require(actual == expected, f'Expected {sorted(expected, key=str)}; got {sorted(actual, key=str)}')


def validate(cq, case, rows):
    if cq == 'CQ1':
        expected = {
            'before': {('P1', 'R3', 540, 720)},
            'old_room_after': set(),
            'new_room_after': {('P1', 'R7', 720, 960), ('P7', 'R7', 720, 960)},
            'old_room_boundary': set(),
        }[case]
        equal(tuples(rows, 'artwork', 'room', 'from', 'to'), expected)
    elif cq == 'CQ2':
        equal(tuples(rows, 'visitor', 'room', 'phase', 'from', 'to'), {
            ('V4', 'R3', 'before', 690, 695),
            ('V5', 'R7', 'after', 740, 745),
        })
    elif cq == 'CQ3':
        expected = {
            'during': {('R5', None, 720, 840), ('R5', 'E45', 720, 840)},
            'reopened': set(),
            'baseline_closure': {('R14', edge, 660, 720) for edge in [None, 'E36', 'E37', 'E41']},
        }[case]
        equal(tuples(rows, 'room', 'edge', 'from', 'to'), expected)
    elif cq == 'CQ4':
        equal(tuples(rows, 'visitor', 'room', 'classification'),
              {('V7', 'R5', 'no_recorded_entry')} if case == 'during' else set())
    elif cq == 'CQ5':
        equal(tuples(rows, 'visitor', 'exhibition', 'artwork', 'room'),
              {('V10', 'E1', poi, 'R8') for poi in ('P4', 'P5', 'P6')} if case == 'during' else set())
    elif cq == 'CQ6':
        actual = tuples(rows, 'change', 'subject', 'relation', 'object')
        activation = {('added', 'E1', 'hosted_in', 'R8')}
        activation |= {('added', poi, 'part_of', 'E1') for poi in ('P4', 'P5', 'P6')}
        activation |= {('added', 'P4', 'displayed_in', 'R8'), ('added', 'P5', 'displayed_in', 'R8'),
                       ('removed', 'P4', 'displayed_in', 'R14'), ('removed', 'P5', 'displayed_in', 'R9')}
        if case == 'activation': equal(actual, activation)
        elif case == 'deactivation':
            equal(actual, {('removed' if c == 'added' else 'added', s, p, o) for c,s,p,o in activation})
        elif case == 'no_change': equal(actual, set())
        elif case == 'relocation':
            # R14 reopens simultaneously; report the full difference, not just P1.
            require({('removed','P1','displayed_in','R3'), ('added','P1','displayed_in','R7'),
                     ('removed','R14','availability','closed')} <= actual, f'Relocation delta mismatch: {actual}')
        elif case == 'closure':
            require({('added','R5','availability','closed'), ('removed','R14','availability','closed'),
                     ('removed','R5','connected_to','R4')} <= actual, f'Closure delta mismatch: {actual}')
        elif case == 'reopening':
            equal(actual, {('removed','R5','availability','closed'), ('added','R5','connected_to','R4')})


def snapshot_difference(graph, before, after):
    """Independent Python set comparison of exported museum facts for CQ6."""
    predicates = {DM[x] for x in ('displayed_in','connected_to','availability','hosted_in','part_of')}
    def snapshot(t):
        facts = set()
        for f in graph.subjects(RDF.type, DM.EffectiveFact):
            pred = graph.value(f, RDF.predicate)
            if pred not in predicates:
                continue
            start, end = int(graph.value(f, DM.startMinute)), int(graph.value(f, DM.endMinute))
            if start <= t < end:
                src, dst = graph.value(f, RDF.subject), graph.value(f, RDF.object)
                src_id = str(graph.value(src, DM.id))
                dst_id = graph.value(dst, DM.id)
                facts.add((src_id, str(pred).split('#')[-1], str(dst_id) if dst_id is not None else str(dst).split('#')[-1]))
        return facts
    a, b = snapshot(before), snapshot(after)
    return {('removed', *x) for x in a-b} | {('added', *x) for x in b-a}


# Default query files are directly executable on the indicated scenario Turtle graph.
# Extra cases change only the VALUES parameter line, and are saved as executable .rq files.
CASES = [
    ('CQ1','before','artwork_relocation',None),
    ('CQ1','old_room_after','artwork_relocation',('R3',720,960)),
    ('CQ1','new_room_after','artwork_relocation',('R7',720,960)),
    ('CQ1','old_room_boundary','artwork_relocation',('R3',720,721)),
    ('CQ2','relocation','artwork_relocation',None),
    ('CQ3','during','room_closure',None),
    ('CQ3','reopened','room_closure',(840,960)),
    ('CQ3','baseline_closure','baseline',(660,720)),
    ('CQ4','during','room_closure',None),
    ('CQ4','reopened','room_closure',('R5',840,960)),
    ('CQ5','during','temporary_exhibition',None),
    ('CQ5','before','temporary_exhibition',('V9',540,960)),
    ('CQ5','after','temporary_exhibition',('V11',540,960)),
    ('CQ5','end_boundary','temporary_exhibition',('V10',900,901)),
    ('CQ6','activation','temporary_exhibition',None),
    ('CQ6','deactivation','temporary_exhibition',(899,900)),
    ('CQ6','no_change','temporary_exhibition',(780,781)),
    ('CQ6','relocation','artwork_relocation',(719,720)),
    ('CQ6','closure','room_closure',(719,720)),
    ('CQ6','reopening','room_closure',(839,840)),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    graphs = {}
    inventory = json.loads((RDF_DIR / 'statistics.json').read_text(encoding='utf-8'))
    for scenario, stats in inventory.items():
        g = Graph().parse(RDF_DIR / f'{scenario}.ttl', format='turtle')
        require(len(g) == stats['triples'], f'{scenario}: triple count mismatch; rerun export')
        for cls, key in [(DM.Node, 'stored_nodes'), (DM.StoredEdge, 'stored_edges'), (DM.EffectiveFact, 'effective_facts')]:
            require(len(set(g.subjects(RDF.type, cls))) == stats[key], f'{scenario}: {key} mismatch')
        graphs[scenario] = g
    print(f'RDFLib: {rdflib.__version__}')
    print(f'Query directory: {QUERIES.resolve()}')
    reports = []
    for cq, case, scenario, params in CASES:
        name = f'{cq}_{case}'
        rows, ms, error = [], None, None
        csv_path = OUT / f'{name}.csv'
        query_path = OUT / f'{name}.rq'
        # Never leave previous result files masquerading as current results.
        csv_path.unlink(missing_ok=True)
        query_path.unlink(missing_ok=True)
        try:
            text = query_text(cq, params)
            query_path.write_text(text, encoding='utf-8')
            cols, rows, ms = run(graphs[scenario], text, cq)
            with csv_path.open('w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=cols)
                writer.writeheader(); writer.writerows(rows)
            validate(cq, case, rows)
            if cq == "CQ6":
                before, after = params or (779, 780)
                equal(tuples(rows, "change", "subject", "relation", "object"),
                      snapshot_difference(graphs[scenario], before, after))
        except Exception as exc:
            error = f'{type(exc).__name__}: {exc}'
        status = 'FAIL' if error else 'PASS'
        timing = 'n/a' if ms is None else f'{ms:.2f} ms'
        print(f'[{status}] {name} | {scenario} | {len(rows)} rows | {timing}')
        for row in rows: print(' ', json.dumps(row, ensure_ascii=False))
        if error: print(' ', error)
        reports.append(dict(cq=cq,case=case,scenario=scenario,parameters=params,rows=rows,
                            elapsed_ms=ms,status=status,error=error))
    (OUT / 'competency_questions_results.json').write_text(json.dumps(reports,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    failures = sum(x['status']=='FAIL' for x in reports)
    print(f'=== SUMMARY: {len(reports)-failures}/{len(reports)} cases passed ===')
    if failures: raise SystemExit(1)
    print('PASS: CQ1-CQ6 executable validation and temporal boundary checks')


if __name__ == '__main__':
    main()
