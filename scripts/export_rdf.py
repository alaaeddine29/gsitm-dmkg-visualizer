"""Export tested app.py's scenario-specific historical records and effective facts.
Run from project root: python scripts/export_rdf.py. No CSV or app edits.
"""
from pathlib import Path
from collections import defaultdict
import json
import os
import sys
import pandas as pd
from rdflib import Graph, Dataset, Namespace, Literal, RDF, RDFS, XSD, URIRef
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
DM = Namespace('https://w3id.org/dmkg-demo/vocab#')
RES = Namespace('https://w3id.org/dmkg-demo/resource/')
TIME = Namespace('http://www.w3.org/2006/time#')
SCENARIOS = ('baseline','artwork_relocation','room_closure','temporary_exhibition')
START, END = 540, 960  # declared demo evaluation window [09:00,16:00)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def clean(x):
    return '' if pd.isna(x) else str(x).strip()


def records(frame):
    return [{k: clean(v) for k,v in row.items()} for row in frame.to_dict('records')]


def uri(scenario, kind, ident):
    return RES[f'{scenario}/{kind}/{quote(str(ident), safe="")}']


def bind(g):
    for p,n in [('dmkg',DM),('res',RES),('time',TIME),('rdf',RDF),('rdfs',RDFS),('xsd',XSD)]:
        g.bind(p,n)


def interval(g, subject, a, b):
    require(isinstance(a,int) and isinstance(b,int) and a < b, f'Invalid interval: {subject}: {a},{b}')
    i = URIRef(str(subject)+'/interval')
    g.add((subject, DM.validDuring, i))
    g.add((subject, DM.startMinute, Literal(a, datatype=XSD.integer)))
    g.add((subject, DM.endMinute, Literal(b, datatype=XSD.integer)))
    g.add((i, RDF.type, TIME.ProperInterval))
    for pred, val, suffix in [(TIME.hasBeginning,a,'begin'),(TIME.hasEnd,b,'end')]:
        instant = URIRef(str(i)+'/'+suffix)
        position = URIRef(str(instant)+'/position')
        g.add((i,pred,instant)); g.add((instant,RDF.type,TIME.Instant))
        g.add((instant,TIME.inTimePosition,position)); g.add((position,RDF.type,TIME.TimePosition))
        g.add((position,TIME.hasTRS,DM.minuteOfDemoDay))
        g.add((position,TIME.numericPosition,Literal(val, datatype=XSD.decimal)))


def statement(g, s, cls, a, p, b):
    for t in (cls,RDF.Statement): g.add((s,RDF.type,t))
    g.add((s,RDF.subject,a)); g.add((s,RDF.predicate,p)); g.add((s,RDF.object,b))


def frames(app, scenario):
    n,e,c = app.scenario_visitor_data(scenario)
    extra = {
        'baseline': ([],[]),
        'artwork_relocation': ([app.scenario1_nodes],[app.scenario1_rel_edges,app.scenario1_evol_edges,app.scenario1_cross_edges]),
        'room_closure': ([app.room_closure_state_nodes,app.room_closure_nodes],[app.room_closure_rel_edges,app.room_closure_edges]),
        'temporary_exhibition': ([app.temporary_exhibition_nodes],[app.temporary_exhibition_rel_edges,app.temporary_exhibition_cross_edges]),
    }[scenario]
    return (pd.concat([app.spatial_nodes,app.poi_nodes,app.diff_nodes,n]+extra[0],ignore_index=True),
            pd.concat([app.spatial_edges,app.poi_edges,app.diff_edges,e,c]+extra[1],ignore_index=True))


def export_scenario(app, scenario, g):
    bind(g)
    nf,ef=frames(app,scenario); nodes,edges=records(nf),records(ef)
    idx={n['id']:n for n in nodes}
    require(len(idx)==len(nodes), 'Duplicate node ID')
    require(len({e['id'] for e in edges})==len(edges), 'Duplicate edge ID')
    N=lambda id: uri(scenario,'node',id)
    E=lambda id: uri(scenario,'edge',id)
    visitor_base={n['visitor_id']:n['id'] for n in nodes if n['dimension']=='mo' and n['node_type']=='V_base'}
    for n in nodes:
        s=N(n['id']); kind=n['node_type']
        require(kind in {'V_base','V_seq','V_diff'},f'Unknown node type {kind}')
        g.add((s,RDF.type,DM.Node)); g.add((s,RDF.type,DM[kind]))
        g.add((s,DM.id,Literal(n['id']))); g.add((s,DM.dimension,Literal(n['dimension'])))
        if n.get('label'): g.add((s,RDFS.label,Literal(n['label'])))
        if n.get('status'): g.add((s,DM.status,Literal(n['status'])))
        if n.get('visitor_id'): g.add((s,DM.visitorId,Literal(n['visitor_id'])))
        entity=n.get('entity_id','')
        if kind!='V_base' and n['dimension']=='mo': entity=visitor_base[n['visitor_id']]
        if entity and kind!='V_base':
            require(entity in idx and idx[entity]['node_type']=='V_base',f'Unknown persistent entity {entity}')
            g.add((s,DM.entity,N(entity)))
        if n.get('room_id') and kind!='V_base':
            require(n['room_id'] in idx,f'Unknown room {n["room_id"]}')
            g.add((s,DM.room,N(n['room_id'])))
        if kind in {'V_seq','V_diff'}:
            a,b=(app.time_to_minutes(n.get(k,'')) for k in ('time_start','time_end'))
            require(a is not None and b is not None, f'Missing node validity: {n["id"]}')
            interval(g,s,int(a),int(b))
    for e in edges:
        require(e['source'] in idx and e['target'] in idx,f'Unresolved edge {e["id"]}')
        s=E(e['id']); p=DM[e['relation']]
        statement(g,s,DM.StoredEdge,N(e['source']),p,N(e['target']))
        g.add((s,DM.id,Literal(e['id']))); g.add((s,DM.edgeType,Literal(e['edge_type'])))
        if e.get('time_start') or e.get('time_end'):
            a,b=(app.time_to_minutes(e.get(k,'')) for k in ('time_start','time_end'))
            require(a is not None and b is not None,f'Incomplete edge validity {e["id"]}')
            interval(g,s,int(a),int(b))
        # Do not assert unconditional subject-predicate-object triples for stored edges.
    # Partition only at event boundaries; merge adjacent intervals for the same fact.
    cuts={START,END}
    event_frames=[app.diff_nodes]
    if scenario=='artwork_relocation': event_frames.append(app.artwork_relocation)
    if scenario=='room_closure': event_frames.append(app.room_closure)
    if scenario=='temporary_exhibition': event_frames.append(app.temporary_exhibition)
    for frame in event_frames:
        for row in records(frame):
            for k in ('time_start','time_end'):
                t=app.time_to_minutes(row.get(k,''))
                if t is not None and START<t<END: cuts.add(int(t))
    cuts=sorted(cuts); spans=defaultdict(list)
    spatial=records(app.spatial_edges); pois=records(app.poi_nodes)
    for a,b in zip(cuts,cuts[1:]):
        facts=set()
        for poi in pois:
            for room in app.effective_artwork_rooms(scenario,poi['id'],a):
                facts.add((poi['id'],'displayed_in',room,''))
        closed=app.baseline_closed_rooms(a)
        if scenario=='room_closure': closed |= set(app.active_room_closure_rows(a)['entity'].astype(str))
        for room in closed: facts.add((room,'availability','closed',''))
        for edge in spatial:
            if edge['relation']=='connected_to' and not ({edge['source'],edge['target']} & closed):
                facts.add((edge['source'],'connected_to',edge['target'],edge['id']))
        if scenario=='temporary_exhibition':
            for row in records(app.active_temporary_exhibition_rows(a)):
                facts.add((row['exhibition'],'hosted_in',row['room'],''))
                for poi in row['poi_ids'].split(';'):
                    if poi.strip(): facts.add((poi.strip(),'part_of',row['exhibition'],''))
        for fact in sorted(facts):
            seq=spans[fact]
            if seq and seq[-1][1]==a: seq[-1]=(seq[-1][0],b)
            else: seq.append((a,b))
    # Observed and room-presence facts are tied to the observation interval, not slider time.
    for n in nodes:
        if n['dimension']=='mo' and n['node_type']=='V_seq':
            a,b=(app.time_to_minutes(n[k]) for k in ('time_start','time_end'))
            spans[(n['id'],'located_in',n['room_id'],'')].append((int(a),int(b)))
    for e in edges:
        if e['relation']=='observed':
            n=idx[e['source']]; a,b=(app.time_to_minutes(n[k]) for k in ('time_start','time_end'))
            require(app.observation_is_valid(scenario,n,e['target']),f'Invalid observation {e["id"]}')
            spans[(e['source'],'observed',e['target'],e['id'])].append((int(a),int(b)))
    count=0
    for (a,p,b,origin), intervals in sorted(spans.items()):
        require(a in idx and (b in idx or p=='availability'),f'Invalid effective fact {a} {p} {b}')
        for start,end in intervals:
            count+=1; s=uri(scenario,'fact',f'F{count:05d}')
            statement(g,s,DM.EffectiveFact,N(a),DM[p],DM.closed if p=='availability' else N(b))
            interval(g,s,start,end)
            if origin: g.add((s,DM.sourceEdge,E(origin)))
    return {'stored_nodes':len(nodes),'stored_edges':len(edges),'effective_facts':count,'triples':len(g)}


def main():
    os.chdir(ROOT); sys.path.insert(0,str(ROOT)); import app
    out=ROOT/'results'/'rdf'; out.mkdir(parents=True,exist_ok=True)
    ds=Dataset(); bind(ds); ontology=ROOT/'ontology'/'dmkg.ttl'
    ds.graph(RES['ontology']).parse(ontology,format='turtle')
    report={}
    for scenario in SCENARIOS:
        g=ds.graph(RES[f'graph/{scenario}']); stats=export_scenario(app,scenario,g)
        path=out/f'{scenario}.ttl'; g.serialize(path,format='turtle')
        check=Graph().parse(path,format='turtle')
        require(len(check)==len(g),f'RDF round-trip mismatch {scenario}')
        for cls,key in [(DM.Node,'stored_nodes'),(DM.StoredEdge,'stored_edges'),(DM.EffectiveFact,'effective_facts')]:
            require(len(set(check.subjects(RDF.type,cls)))==stats[key],f'RDF count mismatch: {scenario} {key}')
        report[scenario]=stats; print(scenario,stats)
    ds.serialize(out/'dmkg.trig',format='trig')
    (out/'statistics.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('PASS: RDF serialization and record-count checks')

if __name__=='__main__': main()
