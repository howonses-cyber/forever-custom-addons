#!/usr/bin/env python3
"""Fail-closed data-only refresh for Forever BiS. Run on the trusted main branch.

No player files, credentials or game APIs are read. Preserve manually reviewed
Wowhead guide/setup rows; refresh only attributed reference rankings and factual
acquisition relationships. Public source changes never execute in the client.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, math, re, subprocess, sys, tempfile, urllib.request, urllib.parse, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
ID='forever-bi-saudit'; PREFIX='ForeverBiSAudit/'
PROFILES={c+':'+s for c,ss in {'WARRIOR':['arms','fury','protection'],'PALADIN':['holy','protection','retribution'],'HUNTER':['beast-mastery','marksmanship','survival'],'ROGUE':['assassination','combat','subtlety'],'PRIEST':['discipline','holy','shadow'],'SHAMAN':['elemental','enhancement','restoration'],'MAGE':['arcane','fire','frost'],'WARLOCK':['affliction','demonology','destruction'],'DRUID':['balance','feral-cat','feral-bear','restoration']}.items() for s in ss}
SLOTS=set('Head Neck Shoulder Back Chest Wrist Hands Waist Legs Feet Finger Trinket MainHand OffHand TwoHand Ranged Relic'.split())
FIELDS=set('class spec slot itemId name rank source sourceKo status faction url rankScore variant requiredLevel phaseUnknown setName details checked'.split())
NORG='zmarotrix/NorgannonDB'; KINDS=('items','npcs','objects','quests','recipes','world')

def sha(b): return hashlib.sha256(b).hexdigest()
def gitblob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def canonical(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def norm(s): return re.sub(r'[^a-z0-9]','',str(s).lower())
def assert_ok(x,msg):
    if not x: raise ValueError(msg)
def profile(r):return r['class']+':'+r['spec']
def rankkey(r):return (r['class'],r['spec'],r['slot'],r['rank'],r['itemId'])
def ident(r):return (r['class'],r['spec'],r['slot'],r['itemId'],r['name'])
def clean(s,n=500):
    assert_ok(isinstance(s,str) and len(s)<=n,'invalid source string')
    assert_ok(not any(ord(c)<32 and c not in '\n\t' for c in s) and '|' not in s,'unsafe source string')
    return s

def validate_snapshot(doc,report,old):
    rows=doc.get('rows',[]); coverage=doc.get('coverage',{}); rc=report.get('coverage',{})
    assert_ok(doc.get('schema')==2 and coverage.get('freshProfiles')==28 and rc.get('profiles')==28,'incomplete live profiles; keep last good release')
    diagnostics=report.get('profiles',[])
    assert_ok(len(diagnostics)==28 and {d.get('spec') for d in diagnostics}==PROFILES and all('error' not in d and d.get('rows',0)>=25 and d.get('slots',0)>=10 for d in diagnostics),'source profile failed or wrong page')
    assert_ok(not report.get('database',{}).get('error') and report.get('database',{}).get('matched',0)>=len(rows)*.8,'item detail source failed or incomplete')
    assert_ok(3500<=len(rows)<=5500,'unexpected total ranking row count')
    keys=set(); seen=set(); groups={}; oldgroups={}
    for r in old:
        if r.get('mode')=='reference':oldgroups.setdefault(profile(r),[]).append(r)
    for raw in rows:
        assert_ok(isinstance(raw,dict) and set(raw)<=FIELDS,'unexpected ranking fields')
        r=raw; p=profile(r)
        assert_ok(p in PROFILES and r['slot'] in SLOTS,'invalid class/spec/slot')
        assert_ok(type(r['rank']) is int and 1<=r['rank']<=10 and type(r['itemId']) is int and 100<=r['itemId']<=999999999,'invalid rank or item ID')
        key=(p,r['slot'],r['rank']);k2=(p,r['slot'],r['itemId'])
        assert_ok(key not in keys and k2 not in seen,'duplicate rank or item in slot');keys.add(key);seen.add(k2)
        assert_ok(r['status'] in ('reference','unknown','locked') and r['faction'] in ('Both','Alliance','Horde'),'invalid source restriction')
        for f,n in [('name',120),('source',240),('sourceKo',500),('details',2000),('setName',120),('checked',32)]:
            if f in r:clean(r[f],n)
        assert_ok(len(r['name'])>2,'empty name')
        u=urllib.parse.urlsplit(r['url']);parts=u.path.strip('/').split('/');slugs={'feral-cat':'feralcat','feral-bear':'feralbear'}
        allowed={r['spec'],slugs.get(r['spec'],r['spec'])}
        if r['spec']=='beast-mastery':allowed.add('beastmastery')
        assert_ok(u.scheme=='https' and u.netloc=='foreverwow.gg' and len(parts)==3 and parts[0]==r['class'].lower() and parts[1] in allowed and parts[2]=='pre-raid' and not u.query and not u.fragment,'wrong ranking source URL')
        v=r.get('rankScore');assert_ok(v is None or type(v) in (int,float) and math.isfinite(v) and 0<=v<=100,'invalid display score')
        if 'requiredLevel' in r:assert_ok(type(r['requiredLevel']) is int and 1<=r['requiredLevel']<=60,'invalid item level')
        groups.setdefault(p,[]).append(r)
    assert_ok(set(groups)==PROFILES and set(oldgroups)==PROFILES,'missing class/spec')
    for p,rs in groups.items():
        prior=oldgroups[p];slots={r['slot'] for r in rs};oldslots={r['slot'] for r in prior}
        assert_ok(len(rs)>=len(prior)*.80 and len(rs)<=len(prior)*1.35 and len(slots)>=10 and oldslots<=slots,f'profile coverage drift {p}; review required')
        oldids={(r['slot'],r['itemId']) for r in prior};newids={(r['slot'],r['itemId']) for r in rs}
        assert_ok(len(oldids&newids)>=.60*len(oldids),f'large replacement in {p}; review required')
    return sorted(rows,key=rankkey)

def merge_rows(incoming,old):
    prior={ident(r):r for r in old if r.get('mode')=='reference'}
    # Preserve exact item-name Korean evidence across rank/profile moves only if consistent.
    names={}; ambiguous=set()
    for r in old:
        k=(r['itemId'],r['name'])
        if r.get('nameKind')=='verified' and r.get('nameKo'):
            v=(r['nameKo'],r['nameKind'])
            if k in names and names[k]!=v:ambiguous.add(k)
            names[k]=v
    out=[]
    for src in incoming:
        r={k:v for k,v in src.items() if k in FIELDS};p=prior.get(ident(r),{});k=(r['itemId'],r['name'])
        r.update(mode='reference',priority=r['rank'],refRank=r['rank'],duplicateName=False)
        r['nameKind']='missing'
        if k in names and k not in ambiguous:r['nameKo'],r['nameKind']=names[k]
        if p:
            # The old reviewed translation is safe only for the unchanged source string.
            if p.get('source')==r.get('source'):
                if p.get('sourceKo'):r['sourceKo']=p['sourceKo']
            if p.get('status')=='locked':r['status']='locked'
            if p.get('phaseUnknown'):r['phaseUnknown']=True
            if p.get('variant'):r['variant']=True
        if r.get('phaseUnknown') and r['status']=='reference':r['status']='unknown'
        r.setdefault('details','')
        out.append(r)
    # Curated guides are not replaced by single-site reference data.
    out.extend(r.copy() for r in old if r.get('mode')=='guide')
    return out

def semantic(rows,facts):
    return sha(canonical({'rows':[{k:v for k,v in r.items() if k!='checked'} for r in rows],'facts':facts}))

def to_py(x):
    if hasattr(x,'items'):
        return {k:to_py(v) for k,v in x.items()}
    return x

def lua_str(s):
    return '"'+''.join('\\'+c if c in ('\\','"') else '\\%03d'%ord(c) if ord(c)<32 or ord(c)==127 else c for c in s)+'"'
def lua_value(v):
    if v is None:return 'nil'
    if type(v) is bool:return 'true' if v else 'false'
    if type(v) in (int,float):
        assert_ok(math.isfinite(v),'nonfinite Lua value');return str(v)
    if isinstance(v,str):return lua_str(v)
    if isinstance(v,list):return '{'+','.join(lua_value(x) for x in v)+'}'
    if isinstance(v,dict):return '{'+','.join('['+lua_value(k)+']='+lua_value(v[k]) for k in sorted(v,key=lambda x:(str(type(x)),str(x))))+'}'
    raise TypeError(type(v))

def load_package(folder,engine,with_facts=True):
    L=engine.LuaRuntime(unpack_returned_tuples=True);B=L.table();load=L.eval('function(p,b) return assert(loadfile(p))("ForeverBiSAudit",b) end')
    for n in ('RankedData.lua','RankScores.lua')+ (('AcquisitionFacts.lua',) if with_facts else ()):load(str(folder/n),B)
    rows=[to_py(B.catalog[i]) for i in range(1,len(B.catalog)+1)]
    # Convert numeric map keys to strings only for canonical JSON fingerprint.
    return rows,to_py(B.rankedMeta),to_py(B.acquisitionFacts) if with_facts else {},to_py(B.acquisitionStats) if with_facts else {}

def read_zip(root,entry,prefix):
    name=entry['archive'];assert_ok(re.fullmatch(r'[A-Za-z0-9_.-]+\.zip',name),'unsafe archive name')
    f=root/'addons'/name;raw=f.read_bytes();assert_ok(sha(raw)==entry['sha256'],'published baseline hash mismatch: '+name)
    with zipfile.ZipFile(f) as z:
        assert_ok(z.testzip() is None,'broken baseline');data={}
        for n in z.namelist():
            assert_ok(n.startswith(prefix) and '..' not in Path(n).parts and '\\' not in n,'unsafe ZIP path')
            if not n.endswith('/'):data[n[len(prefix):]]=z.read(n)
    return f,data

def fetch(url,limit=12_000_000):
    host=urllib.parse.urlsplit(url).hostname;assert_ok(host in ('api.github.com','raw.githubusercontent.com'),'unexpected source host')
    q=urllib.request.Request(url,headers={'User-Agent':'ForeverBiSAudit public data refresh','Accept':'application/json' if host=='api.github.com' else 'application/octet-stream'})
    with urllib.request.urlopen(q,timeout=40) as r:
        assert_ok(urllib.parse.urlsplit(r.geturl()).hostname==host,'source redirect');b=r.read(limit+1)
    assert_ok(0<len(b)<=limit,'source size limit');return b

def norg_fetch(dst):
    commit=json.loads(fetch(f'https://api.github.com/repos/{NORG}/git/ref/heads/main'))['object']['sha']
    assert_ok(re.fullmatch(r'[0-9a-f]{40}',commit),'bad source revision')
    tree=json.loads(fetch(f'https://api.github.com/repos/{NORG}/git/trees/{commit}?recursive=1'))
    assert_ok(not tree.get('truncated'),'incomplete upstream tree')
    index={x['path']:x for x in tree['tree'] if x['type']=='blob'};blobs={}
    for path in [f'data/{k}.lua' for k in KINDS]+['LICENSE','NOTICE.md','data/info.lua']:
        b=fetch(f'https://raw.githubusercontent.com/{NORG}/{commit}/{path}');assert_ok(gitblob(b)==index[path]['sha'],'source blob changed: '+path)
        p=dst/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);blobs[path]=index[path]['sha']
    info=(dst/'data/info.lua').read_text('utf-8');assert_ok('flavor="Forever"' in info and 'interface=16001' in info,'upstream is not the supported Forever client')
    return commit,blobs

def write_rank_data(folder,rows,oldmeta,version,checked):
    refs=[r for r in rows if r['mode']=='reference'];guides=[r for r in rows if r['mode']=='guide'];meta=dict(oldmeta)
    meta.update(profiles=len({profile(r) for r in refs}),rows=len(refs),details=sum(bool(r.get('details')) for r in refs),guideRows=len(guides),guideProfiles=len({profile(r) for r in guides}),verifiedKoreanIds=len({r['itemId'] for r in rows if r.get('nameKind')=='verified'}),checked=checked,sourceScores=sum(r.get('rankScore') is not None for r in refs))
    head=['-- Machine-collected reference rankings; reviewed guide rows preserved separately.','local _,B=...','B.legacyCatalog=B.catalog','B.catalog={}','B.rankedMeta='+lua_value(meta),'B.autoMeta='+lua_value({'version':version,'count':len(refs),'policy':'validated source reference refresh; reviewed guide rows unchanged'}),'B.autoItemIds={}']
    scores={}
    for r in rows:
        row=dict(r);score=row.pop('rankScore',None)
        if r['mode']=='reference' and score is not None:scores[':'.join(str(x) for x in rankkey(r)[:-2]+(r['itemId'],r['rank']))]=score
        head.append('B.catalog[#B.catalog+1]='+lua_value(row))
    (folder/'RankedData.lua').write_text('\n'.join(head)+'\n','utf-8')
    (folder/'RankScores.lua').write_text('-- Source display scores, not simulated DPS.\nlocal _,B=...\nlocal scores='+lua_value(scores)+"\nlocal n=0\nfor _,r in ipairs(B.catalog) do if r.mode=='reference' then local k=table.concat({r.class,r.spec,r.slot,r.itemId,r.rank},':');r.rankScore=scores[k];if r.rankScore~=nil then n=n+1 end end end\nB.rankedMeta.sourceScores=n\n",'utf-8')
    return meta

def build(root):
    from lupa import lua51,luajit21
    cat=json.loads((root/'catalog.json').read_text('utf-8'));apps={x['id']:x for x in cat['apps']};entry=apps[ID];base,data=read_zip(root,entry,PREFIX)
    _,qd=read_zip(root,apps['forever-dungeon-quest-guide'],'ForeverDungeonQuestGuide/')
    parts=entry['version'].split('.');assert_ok(len(parts)==3 and all(x.isdigit() for x in parts),'unsupported version');version='.'.join(parts[:2]+[str(int(parts[2])+1)])
    checked=dt.datetime.now(dt.timezone.utc).date().isoformat()
    with tempfile.TemporaryDirectory(prefix='bis-live-') as tmp:
        work=Path(tmp);folder=work/'ForeverBiSAudit';folder.mkdir();q=work/'qguide';q.mkdir();norg=work/'norg';norg.mkdir()
        for p,b in data.items():dst=folder/p;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(b)
        old,oldmeta,oldfacts,oldstats=load_package(folder,lua51)
        # Run collection in empty scratch space; no stale-profile merge can enter publication.
        subprocess.run([sys.executable,str(root/'scripts/bis_ranked_snapshot.py'),'--out',str(work/'snapshot.json'),'--report',str(work/'report.json')],cwd=work,check=True,timeout=480)
        doc=json.loads((work/'snapshot.json').read_text('utf-8'));report=json.loads((work/'report.json').read_text('utf-8'))
        incoming=validate_snapshot(doc,report,old);rows=merge_rows(incoming,old)
        old_guides=[r for r in old if r.get('mode')=='guide'];assert_ok([r for r in rows if r['mode']=='guide']==old_guides and len(old_guides)==125,'curated guide rows changed')
        meta=write_rank_data(folder,rows,oldmeta,version,checked)
        for p in ('KoreanGameData.lua','KoreanPlaces.lua','SourceFactsData.lua'):(q/p).write_bytes(qd[p])
        commit,blobs=norg_fetch(norg)
        # Reviewed extractor loads upstream data in a restricted Lua environment.
        extractor=(root/'scripts/extract_bis_acquisition_v0100.lua').read_text('utf-8')
        guard="assert(stats.ids==1149 and stats.rows==4408 and stats.matched>900 and stats.paths>800,'source coverage unexpectedly low')"
        assert_ok(guard in extractor,'extractor schema changed; review needed')
        extractor=extractor.replace(guard,"assert(stats.ids>0 and stats.rows>0 and stats.matched>=stats.ids*.85 and stats.paths>=stats.ids*.80,'source coverage unexpectedly low')")
        L=lua51.LuaRuntime(unpack_returned_tuples=True);L.globals().arg=L.table_from([str(folder),str(norg),str(q),str(folder/'AcquisitionFacts.lua'),str(folder/'Docs/AcquisitionAudit_Live.tsv')]);L.execute(extractor)
        new,newmeta,newfacts,stats=load_package(folder,lua51)
        assert_ok([r for r in new if r['mode']=='guide']==old_guides,'guide identity changed in serialization')
        assert_ok(stats['rows']==len(new) and stats['paths']>=oldstats.get('paths',0)*.90,'acquisition coverage regressed')
        # Compare old/new paths by exact item identity. Large regressions are unsafe.
        retained={r['itemId'] for r in new}&{r['itemId'] for r in old};known=[i for i in retained if oldfacts.get(i,{}).get('kinds')]
        lost=[i for i in known if not newfacts.get(i,{}).get('kinds')]
        assert_ok(len(lost)<=max(3,int(len(known)*.03)),f'acquisition paths lost for {len(lost)} retained IDs; review required')
        oldfinger=semantic(old,oldfacts);newfinger=semantic(new,newfacts)
        # A timestamp or upstream commit change alone must not cause a release.
        if oldfinger==newfinger and (folder/'Docs/LiveDataSync.json').exists():
            print('NO_CHANGE',entry['version'],newfinger,flush=True);return None
        # Check the exact same input would not cause a second update.
        assert_ok(merge_rows(incoming,new)==new,'rank refresh is not idempotent')
        def edit(name,pattern,repl):
            p=folder/name;s=p.read_text('utf-8');s,n=re.subn(pattern,lambda _:repl,s,count=1);assert_ok(n==1,'version/UI anchor '+name);p.write_text(s,'utf-8')
        edit('ForeverBiSAudit.toc',r'(?m)^## Version: [^\n]+','## Version: '+version)
        for field in ('version','dataVersion'):edit('Core.lua',r"B\."+field+r" = '[^']+'","B."+field+" = '"+version+"'")
        edit('Core.lua',r"B\.buildDate = '[^']+'","B.buildDate = '"+checked+"'")
        p=folder/'UI.lua';s=p.read_text('utf-8');oldsub="subtitle:SetText('레이드 이전 장비 · 전문 가이드 / 참고 순위 / 착용 비교')";newsub="subtitle:SetText('레이드 이전 · 참고 자료 '..((self.rankedMeta and self.rankedMeta.checked) or '-')..' · 외부 자료 갱신: 관리툴')"
        if oldsub in s:s=s.replace(oldsub,newsub,1)
        assert_ok(newsub in s,'subtitle anchor changed');p.write_text(s,'utf-8')
        p=folder/'RankedRuntime.lua';s=p.read_text('utf-8').replace('획득처는 내장 DB 기준입니다.','외부 자료는 관리툴 업데이트로 갱신합니다.');p.write_text(s,'utf-8')
        p=folder/'Acquisition.lua';p.write_text(p.read_text('utf-8').replace('NorgannonDB 1.9','NorgannonDB'),'utf-8')
        # Original exact historical test count is replaced by dynamic metadata, never by a skipped test.
        p=folder/'tests/test_v090.lua';s=p.read_text('utf-8');orig="pc==28 and rc==4283 and gc==125 and lc>=852";revised="pc==28 and rc==b.rankedMeta.rows and gc==125 and lc==b.rankedMeta.verifiedKoreanIds"
        if orig in s:s=s.replace(orig,revised,1)
        assert_ok(revised in s,'production test guard changed');p.write_text(s,'utf-8')
        for n in ('LICENSE','NOTICE.md'):(folder/'Docs'/('NorgannonDB_'+n+'.txt')).write_bytes((norg/n).read_bytes())
        evidence={'schema':1,'version':version,'checkedUtc':dt.datetime.now(dt.timezone.utc).isoformat(),'referenceSource':'https://foreverwow.gg/','referenceRows':meta['rows'],'profiles':28,'reviewedGuideRows':125,'reviewedGuidePolicy':'unchanged curated guide/setup; source dates remain on rows','sourceSnapshotSha256':sha((work/'snapshot.json').read_bytes()),'sourceReport':report,'norgannonCommit':commit,'norgannonBlobs':blobs,'questGuideSha256':apps['forever-dungeon-quest-guide']['sha256'],'acquisition':stats,'lostPriorPaths':lost,'fingerprint':newfinger,'baselineVersion':entry['version'],'limitations':['Source ranks are single-site reference ranks, not measured DPS.','Community DB relationships may include Classic fallback; server availability is not guaranteed.','Manual Wowhead guide tiers are not overwritten by reference rankings.']}
        (folder/'Docs/LiveDataSync.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2,sort_keys=True)+'\n','utf-8')
        (folder/'Docs/README_LIVE_SYNC_KO.txt').write_text('관리툴 새로고침: 서버에서 검증·배포된 최신 외부 순위와 획득 자료를 확인합니다. GitHub의 주기적 수집이 실패하면 기존 버전을 유지합니다. /비스의 아이템 재조회는 게임 정보만 확인합니다. 와우헤드 전문 가이드의 수동 검증 순위는 별도로 유지하며 참고 순위와 혼합하지 않습니다.\n','utf-8')
        toc=(folder/'ForeverBiSAudit.toc').read_text('utf-8')
        for eng in (lua51,luajit21):
            for test in ('test_ranked.lua','test_v090.lua','test_v0100.lua'):
                R=eng.LuaRuntime(unpack_returned_tuples=True);R.globals().ADDON_ROOT=str(folder)+'/'
                loader=R.eval('function(s) return assert(loadstring(s)) end')
                for line in toc.splitlines():
                    if line.strip().endswith('.lua'):loader((folder/line.strip()).read_text('utf-8'))
                R.execute(f"dofile(ADDON_ROOT..'tests/{test}')")
            rr,mm,ff,ss=load_package(folder,eng)
            assert_ok(rr==new and ss==stats,'cross-runtime production data mismatch')
            print('PASS',eng.__name__,'all existing suites, curated guides, production data',flush=True)
        dest=root/'addons'/f'ForeverBiSAudit_Forever_v{version}_LiveDataSync.zip'
        assert_ok(not dest.exists(),'candidate exists')
        with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for p in sorted(folder.rglob('*')):
                if p.is_file():
                    info=zipfile.ZipInfo(PREFIX+p.relative_to(folder).as_posix(),(2026,12,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.create_system=3;info.external_attr=0o100644<<16;z.writestr(info,p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        with zipfile.ZipFile(dest) as z:assert_ok(z.testzip() is None,'ZIP CRC')
        base.unlink() # only candidate working tree; prior Release remains untouched
        state={'archive':dest.name,'sha256':sha(dest.read_bytes()),'version':version,'oldVersion':entry['version'],'oldSha256':entry['sha256'],'fingerprint':newfinger,'coverage':stats,'referenceRows':meta['rows'],'profiles':28,'guideRows':125}
        (root/'bis-sync/live_candidate.json').write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n','utf-8')
        print('CANDIDATE',json.dumps(state,ensure_ascii=False,sort_keys=True),flush=True)
        return state

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=ROOT);a=p.parse_args();build(a.root.resolve())
if __name__=='__main__':main()
