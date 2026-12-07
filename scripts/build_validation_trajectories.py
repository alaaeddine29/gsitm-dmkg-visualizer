"""Prepare controlled DMKG fixtures; optionally clean five audited baseline annotations."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
OUT = DATA / 'validation'
BAD = {'EC47': ('V2S3','P10'), 'EC48': ('V2S4','P11'),
       'EC49': ('V3S1','P24'), 'EC50': ('V3S2','P28'),
       'EC51': ('V3S3','P27')}
NF = ['id','label','node_type','dimension','visitor_id','room_id','x','y','time_start','time_end']
EF = ['id','source','target','edge_type','relation']


def load(name):
    with (DATA / name).open(encoding='utf-8-sig', newline='') as f:
        return [{k.strip(): v.strip() for k,v in r.items()}
                for r in csv.DictReader(line for line in f if line.strip())]


def save(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)
    tmp.replace(path)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def minutes(t):
    h,m = map(int,t.split(':'))
    require(0 <= h < 24 and 0 <= m < 60, f'Invalid time: {t}')
    return h*60+m


def clock(t):
    return f'{t//60:02d}:{t%60:02d}'


def overlap(a,b,c,d):
    return max(a,c) < min(b,d)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply-baseline-cleanup', action='store_true',
                        help='Remove only the five verified inconsistent observations from data/cross_edges.csv')
    args = parser.parse_args()
    rooms = {r['id']:r for r in load('spatial_nodes.csv')}
    pois = {r['id']:r for r in load('poi_nodes.csv')}
    mo = {r['id']:r for r in load('mo_nodes.csv')}
    cross = load('cross_edges.csv')
    spatial = load('spatial_edges.csv')
    locations = defaultdict(set)
    for e in cross:
        if e['relation']=='located_in' and e['source'] in pois:
            locations[e['source']].add(e['target'])
    directed = {(e['source'],e['target']) for e in spatial if e['relation']=='connected_to'}
    # Verify the original audit, rather than deleting by identifier alone.
    removed = []
    for e in cross:
        if e['id'] not in BAD:
            continue
        expected = BAD[e['id']]
        require(e['relation']=='observed' and (e['source'],e['target'])==expected,
                f'Unexpected contents of {e["id"]}; no changes written')
        require(e['source'] in mo and e['target'] in pois and locations[e['target']]
                and mo[e['source']]['room_id'] not in locations[e['target']],
                f'{e["id"]} no longer matches the original mismatch')
        removed.append(e)
    require(len(removed) in (0,5), 'Partial cleanup detected: inspect cross_edges.csv first')
    cleaned = [e for e in cross if e['id'] not in BAD]
    for e in cleaned:
        if e['relation']=='observed':
            require(e['source'] in mo and e['target'] in pois and
                    mo[e['source']]['room_id'] in locations[e['target']],
                    f'Additional baseline observation mismatch: {e["id"]}')
    relocation = load('scenarios/artwork_relocation.csv')
    closure = load('scenarios/room_closure.csv')
    exhibition = load('scenarios/temporary_exhibition.csv')
    require([(r['entity'],r['room'],r['time_start'],r['time_end']) for r in relocation] ==
            [('P1','R3','09:00','12:00'),('P1','R7','12:00','16:00')],
            'Relocation scenario differs from the controlled protocol')
    require(len(closure)==1 and (closure[0]['entity'],closure[0]['time_start'],closure[0]['time_end'],closure[0]['status'])==
            ('R5','12:00','14:00','closed'), 'Unexpected closure scenario')
    require(len(exhibition)==1 and (exhibition[0]['exhibition'],exhibition[0]['room'],exhibition[0]['time_start'],exhibition[0]['time_end'])==
            ('E1','R8','13:00','15:00') and set(exhibition[0]['poi_ids'].split(';'))=={'P4','P5','P6'}, 'Unexpected exhibition scenario')
    # These are deterministic, synthetic fixtures, not measured visits.
    cases = [
        ('artwork_relocation','V4','R4','R3','11:30','R3',['P1']),
        ('artwork_relocation','V5','R8','R7','12:15','R7',['P1']),
        ('room_closure','V6','R4','R5','11:40','R5',[]),
        ('room_closure','V7','R4','R3','12:30','R4',[]),
        ('room_closure','V8','R4','R5','14:10','R5',[]),
        ('temporary_exhibition','V9','R7','R8','12:30','R8',[]),
        ('temporary_exhibition','V10','R7','R8','13:30','R8',['P4','P5','P6']),
        ('temporary_exhibition','V11','R7','R8','15:10','R8',[]),
    ]
    # Legacy baseline closure is also active in scenario views.
    baseline_closures = []
    diff = {r['id']:r for r in load('diff_nodes.csv')}
    for e in load('diff_edges.csv'):
        if e['relation']=='temporarily_closed':
            a,b = e['source'],e['target']
            if a in rooms and b in diff: a,b=b,a
            require(a in diff and b in rooms, f'Unknown closure endpoints {e["id"]}')
            baseline_closures.append((b,minutes(diff[a]['time_start']),minutes(diff[a]['time_end'])))
    groups = defaultdict(lambda: {'nodes':[], 'edges':[], 'cross':[]})
    report = []
    seen_nodes = set(rooms)|set(pois)|set(mo)|set(diff)
    seen_edges = {e['id'] for name in ['spatial_edges.csv','poi_edges.csv','mo_edges.csv','diff_edges.csv','cross_edges.csv'] for e in load(name)}
    def add_edge(target, eid, source, dest, kind, rel):
        require(eid not in seen_edges, f'Edge ID collision: {eid}')
        seen_edges.add(eid)
        target.append(dict(zip(EF,[eid,source,dest,kind,rel])))
    for scenario,visitor,a,b,start,focus,observed in cases:
        require(a in rooms and b in rooms, f'Unknown rooms: {a}, {b}')
        if (a,b) not in directed:
            require((b,a) in directed, f'No existing directed connection: {a}, {b}')
            a,b=b,a
        require(not any(r['visitor_id']==visitor for r in mo.values()), f'Visitor ID collision: {visitor}')
        g=groups[scenario]; t=minutes(start)
        base='VB'+visitor[1:]
        def add_node(nid, kind, room='', s='', e=''):
            require(nid not in seen_nodes, f'Node ID collision: {nid}')
            seen_nodes.add(nid)
            coords=rooms[room or a]
            g['nodes'].append(dict(zip(NF,[nid,visitor if kind=='V_base' else nid,kind,'mo',visitor,room,coords['x'],coords['y'],s,e])))
        add_node(base,'V_base')
        for i,room in enumerate([a,b],1):
            s=t+5*(i-1); e=s+5; sid=f'{visitor}S{i}'
            closures=baseline_closures+([('R5',720,840)] if scenario=='room_closure' else [])
            require(not any(room==r and overlap(s,e,c,d) for r,c,d in closures),f'{visitor} enters closed room {room}')
            add_node(sid,'V_seq',room,clock(s),clock(e))
            add_edge(g['edges'],f'VAL_{visitor}_I{i}',sid,base,'E_rel','InstanceOf')
            add_edge(g['cross'],f'VAL_{visitor}_L{i}',sid,room,'E_cross','located_in')
            if room==focus:
                for j,p in enumerate(observed,1):
                    require(p in pois, f'Unknown POI: {p}')
                    if scenario=='artwork_relocation':
                        valid=any(r['entity']==p and r['room']==room and minutes(r['time_start'])<=s and e<=minutes(r['time_end']) for r in relocation)
                    elif scenario=='temporary_exhibition':
                        valid=room=='R8' and p in {'P4','P5','P6'} and 780<=s and e<=900
                    else: valid=locations[p]=={room}
                    require(valid,f'Invalid synthetic observation {sid} -> {p}')
                    add_edge(g['cross'],f'VAL_{visitor}_O{j}',sid,p,'E_cross','observed')
        add_edge(g['edges'],f'VAL_{visitor}_E1',f'{visitor}S1',f'{visitor}S2','E_evol','evolves_to')
        report.append({'scenario':scenario,'visitor':visitor,'path':[a,b], 'start':start,'end':clock(t+10),'observed':observed})
    # All checks above finish before any files are written.
    for scenario,g in groups.items():
        folder=OUT/scenario
        save(folder/'mo_nodes.csv',NF,g['nodes'])
        save(folder/'mo_edges.csv',EF,g['edges'])
        save(folder/'cross_edges.csv',EF,g['cross'])
        print(f'{scenario}: {len(g["nodes"])} nodes, {len(g["edges"])+len(g["cross"])} edges')
    if removed:
        save(OUT/'excluded_baseline_observations.csv',EF,removed)
    save(OUT/'baseline_cross_edges_clean.csv',EF,cleaned)
    for row in report:
        print(f'{row["visitor"]}: {" -> ".join(row["path"])} | {row["start"]}-{row["end"]} | observed={row["observed"]}')
    (OUT/'manifest.json').write_text(json.dumps({'synthetic':True,'scenario_isolation':True,'baseline_exclusions':list(BAD),'cases':report},indent=2)+'\n',encoding='utf-8')
    if args.apply_baseline_cleanup and removed:
        save(DATA/'cross_edges.csv',EF,cleaned)
    print(f'Baseline cross edges: {len(cleaned)}; observed: {sum(e["relation"]=="observed" for e in cleaned)}')
    print('Original baseline CSV:', 'cleaned' if args.apply_baseline_cleanup and removed else 'unchanged')
    print('Fixtures written to data/validation/ (not yet loaded by app.py)')
    print('PASS: controlled fixture checks')


if __name__=='__main__':
    main()
