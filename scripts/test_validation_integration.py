"""Run from the revised project: python scripts/test_validation_integration.py."""
from pathlib import Path
from collections import Counter
from unittest.mock import patch
import inspect
import sys
import os
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
import app as dmkg

EXPECTED = {
    'baseline': set(),
    'artwork_relocation': {'V4', 'V5'},
    'room_closure': {'V6', 'V7', 'V8'},
    'temporary_exhibition': {'V9', 'V10', 'V11'},
}


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def captured_edges(scenario, time):
    records = []
    signature = inspect.signature(dmkg.add_edge_with_hover)
    def capture(*args, **kwargs):
        records.append(dict(signature.bind(*args, **kwargs).arguments['edge']))
    with patch.object(dmkg, 'add_edge_with_hover', side_effect=capture):
        dmkg.build_figure(['spatial','poi','mo'], ['V_base','V_seq','V_diff'],
                          ['E_rel','E_evol','E_cross','E_diff'],
                          dmkg.time_to_minutes(time), 'history', scenario)
    return records


def main():
    baseline_nodes = dmkg.mo_nodes.copy(deep=True)
    baseline_cross = dmkg.cross_edges.copy(deep=True)
    scenario_frames = {
        'baseline': ([], []),
        'artwork_relocation': ([dmkg.scenario1_nodes], [dmkg.scenario1_rel_edges, dmkg.scenario1_evol_edges, dmkg.scenario1_cross_edges]),
        'room_closure': ([dmkg.room_closure_state_nodes, dmkg.room_closure_nodes], [dmkg.room_closure_rel_edges, dmkg.room_closure_edges]),
        'temporary_exhibition': ([dmkg.temporary_exhibition_nodes], [dmkg.temporary_exhibition_rel_edges, dmkg.temporary_exhibition_cross_edges]),
    }
    for scenario, expected in EXPECTED.items():
        nodes, edges, cross = dmkg.scenario_visitor_data(scenario)
        visitors = set(nodes['visitor_id'].astype(str))
        require(visitors == {'V1','V2','V3'} | expected, f'{scenario}: visitor leakage or missing fixture')
        lookup = nodes.set_index('id')
        for _, edge in edges[edges['relation'].str.lower().eq('instanceof')].iterrows():
            require(lookup.loc[edge['source'],'node_type']=='V_seq' and lookup.loc[edge['target'],'node_type']=='V_base', f'InstanceOf orientation: {edge["id"]}')
        for _, edge in cross[cross['relation'].eq('observed')].iterrows():
            require(dmkg.observation_is_valid(scenario, lookup.loc[edge['source']], edge['target']), f'Invalid observation: {edge["id"]}')
        sn, se = scenario_frames[scenario]
        all_nodes = pd.concat([dmkg.spatial_nodes,dmkg.poi_nodes,dmkg.diff_nodes,nodes]+sn,ignore_index=True)
        all_edges = pd.concat([dmkg.spatial_edges,dmkg.poi_edges,dmkg.diff_edges,edges,cross]+se,ignore_index=True)
        require(not all_nodes['id'].duplicated().any(),f'{scenario}: duplicate node ID')
        require(not all_edges['id'].duplicated().any(),f'{scenario}: duplicate edge ID')
        ids = set(all_nodes['id'])
        require(set(all_edges['source']) | set(all_edges['target']) <= ids,f'{scenario}: unresolved endpoint')
        print(f'{scenario}: {len(all_nodes)} stored nodes | {len(all_edges)} stored edges | visitors={sorted(visitors)}')
        print('  Node categories:',dict(Counter(all_nodes['node_type'])))
        print('  Dimensions:',dict(Counter(all_nodes['dimension'])))
        print('  Edge categories:',dict(Counter(all_edges['edge_type'])))
        rendered = captured_edges(scenario, '15:59')
        found = {str(r['id']).split('_')[1] for r in rendered if str(r['id']).startswith('VAL_')}
        require(found == expected,f'{scenario}: rendered fixtures differ: {found}')
        rendered_early = captured_edges(scenario,'09:00')
        require(not any(str(r['id']).startswith('VAL_') for r in rendered_early),f'{scenario}: future edges drawn')
        print('  PASS: scenario isolation, identity direction, observation and rendering checks')

    n,e,c = dmkg.scenario_visitor_data('artwork_relocation')
    for v in ('V4','V5'):
        require(len(c[(c['relation']=='observed') & c['source'].str.startswith(v+'S') & (c['target']=='P1')])==1,f'{v}: missing P1 observation')
    n,e,c = dmkg.scenario_visitor_data('room_closure')
    require(dmkg.visitor_states_overlapping_room_interval('R5',720,840,nodes=n).empty,'Closed room contains a recorded visitor state')
    nearby = dmkg.visitor_states_overlapping_room_interval('R4',720,840,nodes=n)
    require('V7' in set(nearby['visitor_id']),'Missing nearby visitor V7')
    for a,b,v in [(0,720,'V6'),(840,960,'V8')]:
        require(v in set(dmkg.visitor_states_overlapping_room_interval('R5',a,b,nodes=n)['visitor_id']),f'{v}: missing open-room visit')
    n,e,c = dmkg.scenario_visitor_data('temporary_exhibition')
    active = dmkg.visitor_states_overlapping_room_interval('R8',780,900,nodes=n)
    require(set(active['visitor_id'])=={'V10'},'Unexpected exhibition visitor')
    observed = c[(c['relation']=='observed') & c['source'].isin(active['id'])]
    require(set(observed['target'])=={'P4','P5','P6'},'Exhibition observations incomplete')
    pd.testing.assert_frame_equal(baseline_nodes,dmkg.mo_nodes)
    pd.testing.assert_frame_equal(baseline_cross,dmkg.cross_edges)
    print('PASS: controlled scenario results and baseline immutability')

if __name__ == '__main__':
    main()
