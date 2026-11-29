#!/usr/bin/env python3
"""Rebuild reviewed V3.0.3 from the exact published V3.0.2 and pinned source facts."""
from pathlib import Path
import base64, gzip, hashlib, json, re, string, tempfile, urllib.request, zipfile, csv, collections
from lupa import lua51

ROOT=Path(__file__).resolve().parent.parent
OLD='ForeverQuestGuide_Forever_v3.0.2_OfflineRewards.zip'
NEW='ForeverQuestGuide_Forever_v3.0.3_PreparationLocations.zip'
OLD_SHA='61f16a600552cb56d03170ad7d55f67c00ba92fc9ce193b4f5ea1461f7e9f3f6'
PIN='d3d144a8b2d32ae7fb6a0390141f35b3aa55d216'
BLOB='34fc2aea8a2788627a93918f40e8032eaa233e6b'
URL=f'https://raw.githubusercontent.com/zmarotrix/NorgannonDB/{PIN}/data/quests.lua'

def sha(b): return hashlib.sha256(b).hexdigest()
def norm(s): return re.sub(r'[\s'+re.escape(string.punctuation)+r'\x00-\x1f]+','',str(s).lower())
def literal(v):
    if isinstance(v,bool): return 'true' if v else 'false'
    if isinstance(v,(int,float)): return format(v,'.17g') if isinstance(v,float) else str(v)
    if isinstance(v,str): return json.dumps(v,ensure_ascii=False)
    if isinstance(v,list): return '{'+','.join(literal(x) for x in v)+'}'
    return '{'+','.join('['+literal(k)+']='+literal(x) for k,x in v.items())+'}'
def table(v): return lua51.lua_type(v)=='table'
def ints(v):
    if not table(v): return []
    return [int(x) for _,x in sorted(v.items()) if isinstance(x,(int,float)) and x and int(x)==x]
def safe_num(x): return isinstance(x,(int,float)) and int(x)==x and abs(x)<2**53

def generate(addon):
    src=urllib.request.urlopen(URL,timeout=90).read()
    assert hashlib.sha1(b'blob '+str(len(src)).encode()+b'\0'+src).hexdigest()==BLOB,'pinned quest source mismatch'
    L=lua51.LuaRuntime(unpack_returned_tuples=True)
    parse=L.eval('''function(src)
      local rows={};local env={NorgannonDB={_PackedLoader=function(_,k)
        assert(k=='quests');return function(id,name,packed)
          local r={};if packed then local f=assert(loadstring('return {'..packed..'}'));setfenv(f,{});r=f() end;r.name=name;rows[id]=r
        end end}}
      local f=assert(loadstring(src));setfenv(f,env);f();return rows end''')
    rows=parse(src.decode('utf-8'))
    G=L.table();L.eval("function(p,g)assert(loadfile(p))('ForeverDungeonQuestGuide',g)end")(str(addon/'SourceFactsData.lua'),G)
    facts=G.sourceFacts.quest
    direct_ids={4808,4810,4907,5522,5531,5462,5465}
    records={};stats=collections.Counter()
    for id,r in sorted(rows.items()):
        f=facts[id]
        if not f or f.excluded or r.hidden or norm(r.name)!=norm(f.name): continue
        q={'name':r.name};stats['matched_quests']+=1
        for a,b in [('races','requiredRaces'),('classes','requiredClasses'),('zoneOrSort','zoneOrSort')]:
            if safe_num(r[a]) and r[a]!=0: q[b]=int(r[a])
        pre=r.prerequisites
        if table(pre):
            for k,to in [('any','preQuestSingle'),('all','preQuestGroup')]:
                arr=ints(pre[k]);
                if arr:q[to]=arr
        if q.get('preQuestSingle') or q.get('preQuestGroup'):stats['quests_with_prerequisites']+=1
        if id in direct_ids and not r.objectives and table(r.starters) and table(r.finishers) and ints(r.starters.npcs) and ints(r.finishers.npcs):
            q['directTurnin']=True;stats['courier_quests']+=1
        obj=r.objectives
        if table(obj) and table(obj.explore) and table(obj.explore.spawns):
            sp={}
            for area,points in obj.explore.spawns.items():
                if not safe_num(area) or area<=0 or not table(points):continue
                pp=[]
                for _,point in sorted(points.items()):
                    if not table(point):continue
                    x,y=point[1],point[2]
                    if isinstance(x,(int,float)) and isinstance(y,(int,float)) and ((0<=x<=100 and 0<=y<=100 and (x or y)) or (x==y==-1)):pp.append([x,y])
                if pp:sp[int(area)]=pp
            if sp:q['eventSpawns']=sp;stats['quests_with_event_locations']+=1
        records[int(id)]=q
    assert stats['matched_quests']>4000 and stats['quests_with_prerequisites']>1000,stats
    for id in (5343,5382,5529,5515,4771,5522,5531,4735):assert id in records,id
    assert records[5515]['preQuestSingle']==[5382] and records[4771]['preQuestSingle']==[5531]
    assert records[5531]['directTurnin'] and records[5522]['directTurnin']
    out=['local _,G=...','local t={}','G.preparationFacts=t','-- Pinned factual records: no authored quest narratives or assets.']
    for id,r in records.items():out.append(f't[{id}]='+literal(r))
    (addon/'PreparationFactsData.lua').write_text('\n'.join(out)+'\n',encoding='utf-8')
    audit=addon/'Docs/PreparationCoverage_v303.csv'
    # Actual route code with sparse real source data and both factions. Fail build on regression.
    L=lua51.LuaRuntime(unpack_returned_tuples=True)
    L.globals().arg=L.table_from({1:str(addon)+'/',2:str(audit)})
    L.execute("assert(loadfile(...))()",str(addon/'tests/test_preparation_v303.lua'))
    counts=collections.Counter(x['pickup_classification'] for x in csv.DictReader(audit.open()))
    report={'source_commit':PIN,'source_blob':BLOB,'facts':dict(stats),'static_dungeon_memberships':sum(counts.values()),'pickup_classifications':dict(counts),'unknown_or_missing':[{'dungeon':r['dungeon'],'quest_id':int(r['quest_id']),'classification':r['pickup_classification']} for r in csv.DictReader(audit.open()) if r['pickup_classification'] in ('unknown','unconfirmed','missing','sourceExcluded')],'full_classifications':dict(collections.Counter(x['full_classification'] for x in csv.DictReader(audit.open()))),'scope':'28 bundled dungeon lists; sparse DB mock; not live game state'}
    (addon/'Docs/PreparationCoverage_v303.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    print('PREPARATION AUDIT',json.dumps(report,ensure_ascii=False),flush=True)

def main():
    old=ROOT/'addons'/OLD; dest=ROOT/'addons'/NEW
    assert sha(old.read_bytes())==OLD_SHA,'baseline SHA mismatch'
    delta=json.loads(gzip.decompress(base64.b64decode((ROOT/'scripts/quest_v3.0.3_delta.gz.b64').read_text())))
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        with zipfile.ZipFile(old) as z:z.extractall(root)
        addon=root/'ForeverDungeonQuestGuide'
        for path,entry in delta.items():
            p=addon/path
            if 'new' in entry:raw=base64.b64decode(entry['new'])
            else:
                lines=p.read_bytes().splitlines(keepends=True)
                for i,j,b in reversed(entry['patch']):lines[i:j]=base64.b64decode(b).splitlines(keepends=True)
                raw=b''.join(lines)
            assert sha(raw)==entry['sha'],path
            p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
        generate(addon)
        with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for p in sorted(addon.rglob('*')):
                if not p.is_file():continue
                info=zipfile.ZipInfo(p.relative_to(root).as_posix(),(2026,11,30,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16
                z.writestr(info,p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    print('BUILT',dest.name,dest.stat().st_size,sha(dest.read_bytes()),flush=True)
if __name__=='__main__':main()
