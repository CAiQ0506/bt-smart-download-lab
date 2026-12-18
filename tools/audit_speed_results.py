"""Check integrity and derive configuration labels from exact commands and telemetry.

Raw trial JSON retains the inherited harness's display labels. They are never
used to infer actual workers or ordinary grants; this audited CSV uses argv
and native state messages and preserves every raw file unchanged.
"""
import csv,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
parts=['main','sensitivity','ablation','grants'];records=[];summary={};transient_grants=0;grant_events=0

def option(command,name,default=None):
    return command[command.index(name)+1] if name in command else default

for part in parts:
    home=ROOT/'experiments/data'/('speed-'+part)
    plan=json.loads((home/'plan.json').read_text('utf-8'));rows=json.loads((home/'results.json').read_text('utf-8'))
    assert len(rows)==len(plan['schedule'])
    for row in rows:
        evidence=home/'trials'/row['tag'];command=json.loads((evidence/'command.json').read_text('utf-8'))
        assert not row['errors'],(part,row['tag'],row['errors'])
        assert row['unavailable_requests']==0,(part,row['tag'])
        if row['success']:
            assert row['matched_files']==plan['files']
            assert row['verified_pieces']==plan['pieces']
            assert row['wire_bytes']>=plan['bytes']
        controller=json.loads((evidence/'controller.json').read_text('utf-8'))
        states=json.loads((evidence/'states.json').read_text('utf-8'))
        for state in controller:
            assert 0<=state['blocks_active']<=48
            assert 0<=state['slices_pending']<=512
            assert 1<=state['threads_actual']<=16
            assert 0<=state['granted']<=16
            # Controller and choker have different epochs. A reduced target takes
            # effect at the next choke event, not at every telemetry sample.
            if state['granted']>state['regular_optimized']+state['optimistic']:
                transient_grants+=1
                later=[s for s in controller if state['seconds']+.8<=s['seconds']<state['seconds']+1.05]
                assert later and all(s['granted']<=s['regular_optimized']+s['optimistic'] for s in later)
        for line in (evidence/'client.log').read_text('utf-8').splitlines():
            if line.startswith('SMART_GRANTS '):
                _,seconds,k,o,actual,interested=line.split();grant_events+=1
                assert int(actual)<=int(k)+int(o)
        records.append({'part':part,'tag':row['tag'],'variant':row['variant'],'scenario':row['scenario'],
                        'success':row['success'],'seconds':row['seconds'],
                        'complete_goodput_mib_s':row['goodput_mib_s'],
                        'configured_workers':option(command,'--threads'),
                        'configured_regular':option(command,'--regular','not configurable in course baseline'),
                        'configured_optimistic':option(command,'--optimistic','course policy'),
                        'observed_workers':','.join(map(str,sorted({int(s[1]) for s in states}))),
                        'observed_regular':','.join(map(str,sorted({int(s[2]) for s in states}))),
                        'controller_updates':row['controller_decisions'],
                        'verified_pieces':row['verified_pieces'],'matched_files':row['matched_files'],
                        'cpu_seconds':row['cpu_seconds'],'peak_rss_mib':row['peak_rss_mib'],
                        'duplicates_source_payload_bytes':row['duplicate_wire_bytes'],
                        'received_upload_bytes':row['upload_bytes']})
    summary[part]={'runs':len(rows),'complete_runs':sum(r['success'] for r in rows),
                   'failed_runs':sum(not r['success'] for r in rows),
                   'raw_results_sha256':hashlib.sha256((home/'results.json').read_bytes()).hexdigest()}
out=ROOT/'results/speed-normalized-results.csv'
with out.open('w',encoding='utf-8-sig',newline='') as stream:
    writer=csv.DictWriter(stream,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
audit={'measurement_audit_passed':True,'parts':summary,'formal_trials':len(records),
       'complete_runs':sum(r['success'] for r in records),'completed_files_and_pieces_match':True,
       'invalid_requests':0,'unrecorded_server_errors':0,'controller_hard_bounds_valid':True,
       'grant_events_within_budget':grant_events,'grant_target_transition_samples':transient_grants,
       'grant_timing':'a reduced ordinary target applies at the next 0.75-second choke epoch; transition samples are retained',
       'configuration_labels':'derived from exact argv and native SMART_STATE/SPEED_STATE; inherited raw workers/regular display labels are not runtime observations',
       'raw_data_unchanged':True,'normalized_csv_sha256':hashlib.sha256(out.read_bytes()).hexdigest()}
(ROOT/'results/speed-validation.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(audit,ensure_ascii=False))
