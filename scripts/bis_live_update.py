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

# The source now publishes two-hand rankings instead of separate one-hand
# tables for these six reviewed profiles. Keep the older one-hand lists as
# clearly dated reference material, never silently promote them to current.
WEAPON_LAYOUT_PROFILES={'DRUID:feral-bear','DRUID:feral-cat','HUNTER:beast-mastery','HUNTER:marksmanship','HUNTER:survival','SHAMAN:enhancement'}
CORE_SLOTS=set('Head Neck Shoulder Back Chest Wrist Hands Waist Legs Feet Finger Trinket TwoHand'.split())
def reviewed_weapon_layout(p,slots,missing,reasons,rows):
    if p not in WEAPON_LAYOUT_PROFILES or set(reasons)!= {'slot-coverage'}:return False
    if not missing or not missing<= {'MainHand','OffHand'}:return False
    required=CORE_SLOTS|({'Ranged'} if p.startswith('HUNTER:') else {'Relic'})
    if not required<=slots:return False
    # An actual populated two-hand table is required; do not infer it from IDs.
    return sum(r['slot']=='TwoHand' for r in rows)>=5

def retained_record(r,held=None,retained=None):
    return r.get('mode')=='reference' and (profile(r) in (held or {}) or r['slot'] in (retained or {}).get(profile(r),{}))

def validate_snapshot(doc,report,old,held=None,retained=None):
    """Validate every raw row. Preserve entire prior profile if its shape drifts.
    Strict callers reject drift; publishing callers record isolated hold reasons.
    """
    rows=doc.get('rows',[]); coverage=doc.get('coverage',{}); rc=report.get('coverage',{})
    partial=held is not None and retained is not None
    diagnostics=report.get('profiles',[])
    assert_ok(doc.get('schema')==2 and len(diagnostics)==28 and {d.get('spec') for d in diagnostics}==PROFILES,'invalid source manifest')
    good={d['spec']:d for d in diagnostics if 'error' not in d and d.get('rows',0)>=25 and d.get('slots',0)>=10}
    assert_ok(good and coverage.get('freshProfiles')==len(good)==rc.get('profiles') and (partial or len(good)==28),'incomplete live profiles; keep last good release')
    assert_ok(not report.get('database',{}).get('error') and report.get('database',{}).get('matched',0)>=len(rows)*.8,'item detail source failed or incomplete')
    assert_ok((25*len(good)<=len(rows)<=len(good)*len(SLOTS)*10) if partial else (3500<=len(rows)<=5500),'unexpected total ranking row count')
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
    assert_ok(set(groups)==set(good) and set(oldgroups)==PROFILES,'missing class/spec or cached rows marked fresh')
    if partial:
        for p in sorted(PROFILES-set(good)):
            held[p]={'reasons':['source-unavailable'],'previousRows':len(oldgroups[p]),'sourceRows':0}
            print('PROFILE_HELD',p,json.dumps(held[p],sort_keys=True),flush=True)
    for p,rs in groups.items():
        prior=oldgroups[p];slots={r['slot'] for r in rs};oldslots={r['slot'] for r in prior}
        oldids={(r['slot'],r['itemId']) for r in prior};newids={(r['slot'],r['itemId']) for r in rs}
        overlap=len(oldids&newids)/max(1,len(oldids))
        reasons=[]
        if not (.80*len(prior)<=len(rs)<=1.35*len(prior)):reasons.append('row-count')
        if len(slots)<10 or not oldslots<=slots:reasons.append('slot-coverage')
        if overlap<.60:reasons.append('item-overlap')
        if partial:
            assert_ok(good[p]['rows']==len(rs) and good[p]['slots']==len(slots),'profile diagnostic mismatch: '+p)
            missing=oldslots-slots
            if missing:
                retained[p]={slot:True for slot in sorted(missing)}
                print('PROFILE_SLOT_REFRESH',p,json.dumps({'missingSlots':sorted(missing),'sourceRows':len(rs)},sort_keys=True),flush=True)
            continue
        if reasons:
            info={'reasons':reasons,'previousRows':len(prior),'sourceRows':len(rs),'missingSlots':sorted(oldslots-slots),'newSlots':sorted(slots-oldslots),'itemOverlap':round(overlap,4)}
            if retained is not None and held is not None and reviewed_weapon_layout(p,slots,oldslots-slots,reasons,rs):
                retained[p]={slot:True for slot in sorted(oldslots-slots)}
                print('PROFILE_SLOT_REFRESH',p,json.dumps(info,sort_keys=True),flush=True)
                continue
            if held is None:raise ValueError(f'profile coverage drift {p}; review required: {info}')
            held[p]=info
            print('PROFILE_HELD',p,json.dumps(info,sort_keys=True),flush=True)
    if held is not None:
        # Individual held profiles never enter new ranking data. Require a majority of intact profiles.
        if not partial:assert_ok(len(held)<=14,'too many profile changes; preserve whole published addon')
        return sorted((r for r in rows if profile(r) not in held),key=rankkey)
    return sorted(rows,key=rankkey)

def merge_rows(incoming,old,held=None,retained=None):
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
    # Preserve held profiles byte-for-byte at the record level, including dates.
    out.extend(r.copy() for r in old if retained_record(r,held,retained))
    out.sort(key=rankkey)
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

def expanded_guides(folder,engine):
    L=engine.LuaRuntime(unpack_returned_tuples=True);B=L.table()
    load=L.eval('function(p,b) return assert(loadfile(p))("ForeverBiSAudit",b) end')
    for n in ('RankedData.lua','RankScores.lua','WowheadGuideData.lua'):
        if (folder/n).exists():load(str(folder/n),B)
    return [to_py(B.catalog[i]) for i in range(1,len(B.catalog)+1) if B.catalog[i]['mode']=='guide'],to_py(B.rankedMeta)

def refresh_guide_metadata(folder):
    p=folder/'WowheadGuideData.lua'
    if not p.exists():return
    source=p.read_text('utf-8')
    marker='-- Combined reference and guide identity coverage (computed at load)'
    if marker in source:return
    replacement=marker+'''
do
 local ids={}
 for _,r in ipairs(B.catalog) do
  if r.nameKind=='verified' then ids[r.itemId]=true end
 end
 local n=0
 for _ in pairs(ids) do n=n+1 end
 B.rankedMeta.verifiedKoreanIds=n
end'''
    result,count=re.subn(r'(?m)^B\.rankedMeta\.verifiedKoreanIds=\d+$',lambda _:replacement,source)
    assert_ok(count==1,'extended guide metadata schema changed; preserve current release')
    p.write_text(result,'utf-8')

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

def write_rank_data(folder,rows,oldmeta,version,checked,held,retained=None):
    refs=[r for r in rows if r['mode']=='reference'];guides=[r for r in rows if r['mode']=='guide'];meta=dict(oldmeta)
    meta.update(profiles=len({profile(r) for r in refs}),rows=len(refs),details=sum(bool(r.get('details')) for r in refs),guideRows=len(guides),guideProfiles=len({profile(r) for r in guides}),verifiedKoreanIds=len({r['itemId'] for r in rows if r.get('nameKind')=='verified'}),checked=checked,sourceScores=sum(r.get('rankScore') is not None for r in refs))
    meta['heldProfiles']={p:True for p in held}
    meta['freshProfiles']=28-len(held)
    meta['retainedSlots']=retained or {}
    meta['retainedReferenceRows']=sum(retained_record(r,held,retained) for r in refs)
    meta['currentReferenceRows']=len(refs)-meta['retainedReferenceRows']
    head=['-- Machine-collected reference rankings; reviewed guide rows preserved separately.','local _,B=...','B.legacyCatalog=B.catalog','B.catalog={}','B.rankedMeta='+lua_value(meta),'B.autoMeta='+lua_value({'version':version,'count':len(refs),'policy':'validated source reference refresh; reviewed guide rows unchanged'}),'B.autoItemIds={}']
    scores={}
    for r in rows:
        row=dict(r);score=row.pop('rankScore',None)
        if r['mode']=='reference' and score is not None:scores[':'.join(str(x) for x in rankkey(r)[:-2]+(r['itemId'],r['rank']))]=score
        head.append('B.catalog[#B.catalog+1]='+lua_value(row))
    (folder/'RankedData.lua').write_text('\n'.join(head)+'\n','utf-8')
    (folder/'RankScores.lua').write_text('-- Source display scores, not simulated DPS.\nlocal _,B=...\nlocal scores='+lua_value(scores)+"\nlocal n=0\nfor _,r in ipairs(B.catalog) do if r.mode=='reference' then local k=table.concat({r.class,r.spec,r.slot,r.itemId,r.rank},':');r.rankScore=scores[k];if r.rankScore~=nil then n=n+1 end end end\nB.rankedMeta.sourceScores=n\n",'utf-8')
    return meta

def patch_slot_freshness_ui(folder):
    """Keep missing source slots visible but mark every old rank and its date."""
    p=folder/'RankedRuntime.lua';source=p.read_text('utf-8')
    marker='function B:RankIsRetained(row)'
    if marker not in source:
        anchor='function B:RankLabel(r,mode)'
        assert_ok(source.count(anchor)==1,'rank display schema changed')
        source=source.replace(anchor,'''function B:RankIsRetained(row)
 if not row or row.mode~='reference' or not row.class or not row.spec then return false end
 local m=self.rankedMeta or {};local k=row.class..':'..row.spec
 local slots=m.retainedSlots and m.retainedSlots[k]
 return not not ((m.heldProfiles and m.heldProfiles[k]) or (slots and slots[row.slot]))
end
function B:RankLabel(r,mode)
 if self:RankIsRetained(r) then return r.rank and (r.rank..'순위(이전)') or '이전 자료' end''',1)
        anchor=" return 'ForeverWoW.gg'\nend\nfunction B:RankIsRetained"
        assert_ok(source.count(anchor)==1,'source display schema changed')
        source=source.replace(anchor," return self:RankIsRetained(row) and 'ForeverWoW.gg · 이전 자료' or 'ForeverWoW.gg'\nend\nfunction B:RankIsRetained",1)
        p.write_text(source,'utf-8')
    p=folder/'UI.lua';source=p.read_text('utf-8')
    marker="local retained=B.rankedMeta and B.rankedMeta.retainedSlots"
    if marker not in source:
        anchor=" local state\n if B.db.rankSource=='raid'"
        assert_ok(source.count(anchor)==1,'source status schema changed')
        source=source.replace(anchor," "+marker+" and B.rankedMeta.retainedSlots[B.db.class..':'..B.db.spec]\n local state\n if B.db.rankSource=='raid'",1)
        anchor="else state=held and '갱신 보류 · 기존 자료 유지' or '기존 독립 순위' end"
        assert_ok(source.count(anchor)==1,'reference status schema changed')
        source=source.replace(anchor,"else state=held and '갱신 보류 · 기존 자료 유지' or (retained and '최신 수집 · 미수집 부위 이전 자료' or '원천 순위 '..((B.rankedMeta and B.rankedMeta.checked) or '-')) end",1)
        p.write_text(source,'utf-8')
    p=folder/'tests/test_slot_freshness.lua'
    p.write_text("""local B={}
assert(loadfile(ADDON_ROOT..'RankedRuntime.lua'))('ForeverBiSAudit',B)
B.rankedMeta={heldProfiles={['MAGE:frost']=true},retainedSlots={['SHAMAN:enhancement']={MainHand=true,OffHand=true}}}
local function r(c,s,k,m)return {class=c,spec=s,slot=k,mode=m or 'reference',rank=1}end
local mh=r('SHAMAN','enhancement','MainHand')
assert(B:RankIsRetained(mh) and B:RankLabel(mh)=='1순위(이전)')
assert(B:RankSite(mh):find('이전 자료',1,true))
local two=r('SHAMAN','enhancement','TwoHand')
assert(not B:RankIsRetained(two) and B:RankLabel(two)=='1순위')
assert(B:RankIsRetained(r('MAGE','frost','Head')))
assert(not B:RankIsRetained(r('SHAMAN','enhancement','MainHand','guide')))
assert(not B:RankIsRetained(r('SHAMAN','enhancement','MainHand','wowf')))
print('PASS retained slot and held profile labels; other sources isolated')
""",'utf-8')

def verify_slot_policy():
    # Exercise the precise exception; it is not permission to drop arbitrary slots.
    p='SHAMAN:enhancement';slots=CORE_SLOTS|{'Relic'}
    rows=[{'slot':'TwoHand'} for _ in range(10)]
    assert reviewed_weapon_layout(p,slots,{'MainHand','OffHand'},['slot-coverage'],rows)
    assert not reviewed_weapon_layout(p,slots-{'Back'},{'MainHand','Back'},['slot-coverage'],rows)
    assert not reviewed_weapon_layout('MAGE:frost',slots,{'OffHand'},['slot-coverage'],rows)
    assert not reviewed_weapon_layout(p,slots,{'OffHand'},['slot-coverage','item-overlap'],rows)
    assert not reviewed_weapon_layout(p,slots,{'OffHand'},['slot-coverage'],rows[:1])
    assert retained_record({'class':'SHAMAN','spec':'enhancement','slot':'MainHand','mode':'reference'},{},{p:{'MainHand':True}})
    assert not retained_record({'class':'SHAMAN','spec':'enhancement','slot':'MainHand','mode':'guide'},{},{p:{'MainHand':True}})

def apply_ui(folder):
    def update(name, changes):
        p=folder/name;s=p.read_text('utf-8')
        for a,b in changes:
            # When the replacement is a substring of the old wording, test the old anchor first.
            if b in s and b not in a:continue
            if a in s:s=s.replace(a,b)
            else:assert_ok(b in s,'UI anchor changed: '+name+' / '+a[:100])
        p.write_text(s,'utf-8')
    update('RankedRuntime.lua',[
        ("return ({[1]='1순위',[2]='2순위',[3]='3순위',[4]='상황별'})[r.tier or r.rank] or '참고'", "return ({[1]='1순위',[2]='2순위',[3]='3순위',[4]='상황별'})[r.tier or r.rank] or '등급 미등록'"),
        ("return r.rank and (r.rank..'위(참고)') or '미확인'", "return r.rank and (r.rank..'순위') or '순위 미등록'"),
        ("if row.nameKo then return row.nameKo..(row.nameKind=='provisional' and ' (번역 참고)' or '') end", "if row.nameKo and row.nameKind~='provisional' then return row.nameKo end"),
        ('획득처는 내장 DB 기준입니다.','외부 자료는 관리툴 업데이트로 갱신합니다.'),
        ("' · 개별 스탯 참고'", "' · ForeverWoW.gg 부위별 순위'"),
        ("획득 경로 자료 없음 · 아이템 #","획득처 미등록 · 아이템 #"),
    ])
    update('UI.lua',[
        ("reference='스탯 참고 순위'", "reference='부위별 순위'"),
        ("평가: 외부 사이트의 개별 스탯 참고 순위 (최종 비스 아님)","순위 기준: ForeverWoW.gg 부위별 스탯 평가 · 장비 조합 전체 최적화와 별개"),
        ("순위: ForeverWoW.gg 참고", "순위: ForeverWoW.gg"),
        ("개별 스탯 참고 자료이며 최종 비스 순위가 아닙니다.","ForeverWoW.gg 부위별 순위 · 착용 점수와 별개."),
        ("subtitle:SetText('레이드 이전 장비 · 전문 가이드 / 참고 순위 / 착용 비교')", "subtitle:SetText('레이드 이전 · 외부 자료 갱신: 관리툴')"),
        ("공식 한글명은 게임 조회 우선 · 참고 순위와 착용 점수는 별개", "공식 한글명은 게임 조회 우선 · 장비 순위와 착용 점수는 별개"),
        ("전문 가이드 미검증", "전문 가이드 미수록"),
        (" if B.RankHasAcquisition and not B:RankHasAcquisition(r) then return '경로 자료 없음',1,.72,.36 end", " if B.AcquisitionEvidence then local k=B:AcquisitionEvidence(r);if k=='missing' then return '경로 미등록',1,.72,.36 end end"),
        (" return '획득 경로',.55,.81,.71", " local k=B.AcquisitionEvidence and B:AcquisitionEvidence(r) or 'ranking'\n if k=='database' then return 'DB 경로',.55,.81,.71 end\n if k=='guide' then return '가이드 경로',.55,.81,.71 end\n return '원문 경로',.72,.78,.86"),
        (" counts:SetText(string.format('표시 %d개 · %s · %s',n,modeLabels[mode] or '',B:RankHasGuide(B.db.class,B.db.spec) and '전문 가이드 확보' or '전문 가이드 미수록'))", " local held=B.rankedMeta and B.rankedMeta.heldProfiles and B.rankedMeta.heldProfiles[B.db.class..':'..B.db.spec]\n local state=held and '부위별 순위 갱신 보류 · 기존 자료 유지' or (B:RankHasGuide(B.db.class,B.db.spec) and '전문 가이드 확보' or '전문 가이드 미수록')\n counts:SetText(string.format('표시 %d개 · %s · %s',n,modeLabels[mode] or '',state))"),
    ])
    update('Acquisition.lua',[
        ('NorgannonDB 1.9','NorgannonDB'),
        ("function B:RankHasAcquisition(row)\n local f=self:AcquisitionFact(row)\n if f and type(f.kinds)=='table' and next(f.kinds) then return true end\n return meaningful(row.acquisition) or meaningful(row.details) or meaningful(row.sourceKo) or meaningful(row.source)\nend", "function B:AcquisitionEvidence(row)\n local f=self:AcquisitionFact(row)\n if f and type(f.kinds)=='table' and next(f.kinds) then return 'database' end\n if row.mode=='guide' and meaningful(row.acquisition) then return 'guide' end\n if meaningful(row.acquisition) or meaningful(row.details) or meaningful(row.sourceKo) or meaningful(row.source) then return 'ranking' end\n return 'missing'\nend\nfunction B:RankHasAcquisition(row) return self:AcquisitionEvidence(row)~='missing' end"),
        ("and s~='제작 · 제작법 상세 확인'", "and s~='제작 · 제작법 상세 확인' and s~='출처' and s~='출처 확인 필요' and s~='Source'"),
    ])
    update('Core.lua',[("스탯 참고: ForeverWoW.gg", "부위별 순위: ForeverWoW.gg")])
    update('tests/test_v090.lua',[("=='1위(참고)','reference rank distinct'", "=='1순위','reference rank label'" )])
    update('tests/test_v0100.lua',[("ck(b:RankHasAcquisition(a) and not b:RankHasAcquisition(c),'source status distinct from old status');", "ck(b:RankHasAcquisition(a) and not b:RankHasAcquisition(c),'source status distinct from old status');ck(b:AcquisitionEvidence(a)=='database' and b:AcquisitionEvidence(c)=='missing','DB evidence classification');ck(b:AcquisitionEvidence({itemId=99,name='X',mode='reference',source='Source'})=='missing','generic source is not an acquisition path');ck(b:RankLabel({rank=2,mode='reference'})=='2순위','rank label without ambiguous suffix');")])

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
        old_full_guides,old_full_meta=expanded_guides(folder,lua51)
        protected_names=('WowfData.lua','RaidData.lua','RaidRuntime.lua','AcquisitionSupplement.lua','FarmTracker.lua')
        protected={n:sha((folder/n).read_bytes()) for n in protected_names if (folder/n).exists()}
        # Run collection in empty scratch space; no stale-profile merge can enter publication.
        subprocess.run([sys.executable,str(root/'scripts/bis_ranked_snapshot.py'),'--out',str(work/'snapshot.json'),'--report',str(work/'report.json')],cwd=work,check=True,timeout=480)
        doc=json.loads((work/'snapshot.json').read_text('utf-8'));report=json.loads((work/'report.json').read_text('utf-8'))
        verify_slot_policy()
        held={};retained={};incoming=validate_snapshot(doc,report,old,held,retained);rows=merge_rows(incoming,old,held,retained)
        assert_ok([r for r in rows if retained_record(r,held,retained)]==sorted([r for r in old if retained_record(r,held,retained)],key=rankkey),'retained prior ranks or dates changed')
        assert_ok({(profile(r),r['slot'],r['itemId'],r['rank']) for r in incoming}=={(profile(r),r['slot'],r['itemId'],r['rank']) for r in rows if r['mode']=='reference' and not retained_record(r,held,retained)},'fresh source ranks not fully represented')
        assert_ok({profile(r) for r in rows if r['mode']=='reference'}==PROFILES,'merged profiles incomplete')
        for p in held:
            assert_ok([r for r in rows if r['mode']=='reference' and profile(r)==p]==sorted([r for r in old if r['mode']=='reference' and profile(r)==p],key=rankkey),'held profile changed: '+p)
        old_guides=[r for r in old if r.get('mode')=='guide'];assert_ok([r for r in rows if r['mode']=='guide']==old_guides and len(old_guides)==oldmeta['guideRows'],'curated guide rows changed')
        meta=write_rank_data(folder,rows,oldmeta,version,checked,held,retained)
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
        retained_ids={r['itemId'] for r in new}&{r['itemId'] for r in old};known=[i for i in retained_ids if oldfacts.get(i,{}).get('kinds')]
        lost=[i for i in known if not newfacts.get(i,{}).get('kinds')]
        assert_ok(len(lost)<=max(3,int(len(known)*.03)),f'acquisition paths lost for {len(lost)} retained IDs; review required')
        oldfinger=semantic(old,oldfacts);newfinger=semantic(new,newfacts)
        # A timestamp or upstream commit change alone must not cause a release.
        if oldfinger==newfinger and set(oldmeta.get('heldProfiles') or {})==set(held) and (oldmeta.get('retainedSlots') or {})==retained and (folder/'tests/test_slot_freshness.lua').exists() and (folder/'Docs/LiveDataSync.json').exists() and (not (folder/'WowheadGuideData.lua').exists() or '-- Combined reference and guide identity coverage (computed at load)' in (folder/'WowheadGuideData.lua').read_text('utf-8')):
            print('NO_CHANGE',entry['version'],newfinger,flush=True);return None
        # Check the exact same input would not cause a second update.
        assert_ok(merge_rows(incoming,new,held,retained)==new,'rank refresh is not idempotent')
        def edit(name,pattern,repl):
            p=folder/name;s=p.read_text('utf-8');s,n=re.subn(pattern,lambda _:repl,s,count=1);assert_ok(n==1,'version/UI anchor '+name);p.write_text(s,'utf-8')
        edit('ForeverBiSAudit.toc',r'(?m)^## Version: [^\n]+','## Version: '+version)
        for field in ('version','dataVersion'):edit('Core.lua',r"B\."+field+r" = '[^']+'","B."+field+" = '"+version+"'")
        edit('Core.lua',r"B\.buildDate = '[^']+'","B.buildDate = '"+checked+"'")
        if (folder/'WowfData.lua').exists():
            assert_ok((folder/'tests/test_wowf.lua').exists() and 'SelectRankSource' in (folder/'UI.lua').read_text('utf-8'),'WOWF source UI/test missing')
        else:
            apply_ui(folder)
        patch_slot_freshness_ui(folder)
        refresh_guide_metadata(folder)
        full_guides,full_meta=expanded_guides(folder,lua51)
        assert_ok(full_guides==old_full_guides,'expanded Wowhead guide records changed')
        assert_ok(full_meta['guideRows']==len(full_guides)==old_full_meta['guideRows'],'expanded guide coverage changed')
        assert_ok(full_meta.get('guideCoverage')==old_full_meta.get('guideCoverage'),'guide coverage metadata changed')
        for name,digest in protected.items():
            assert_ok(sha((folder/name).read_bytes())==digest,'unrelated source/runtime changed: '+name)
        guard=(folder/'tests/test_v090.lua').read_text('utf-8')
        assert_ok('rc==b.rankedMeta.rows' in guard and 'lc==b.rankedMeta.verifiedKoreanIds' in guard,'production coverage assertion absent')
        for n in ('LICENSE','NOTICE.md'):(folder/'Docs'/('NorgannonDB_'+n+'.txt')).write_bytes((norg/n).read_bytes())
        evidence={'schema':1,'version':version,'checkedUtc':dt.datetime.now(dt.timezone.utc).isoformat(),'referenceSource':'https://foreverwow.gg/','referenceRows':meta['rows'],'profiles':28,'freshProfiles':28-len(held),'heldProfiles':held,'retainedSlots':retained,'currentReferenceRows':meta['currentReferenceRows'],'retainedReferenceRows':meta['retainedReferenceRows'],'reviewedGuideRows':len(full_guides),'reviewedGuidePolicy':'unchanged curated guide/setup; source dates remain on rows','sourceSnapshotSha256':sha((work/'snapshot.json').read_bytes()),'sourceReport':report,'norgannonCommit':commit,'norgannonBlobs':blobs,'questGuideSha256':apps['forever-dungeon-quest-guide']['sha256'],'acquisition':stats,'lostPriorPaths':lost,'fingerprint':newfinger,'baselineVersion':entry['version'],'limitations':['Source ranks are single-site reference ranks, not measured DPS.','Community DB relationships may include Classic fallback; server availability is not guaranteed.','Manual Wowhead guide tiers are not overwritten by reference rankings.']}
        (folder/'Docs/LiveDataSync.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2,sort_keys=True)+'\n','utf-8')
        (folder/'Docs/README_LIVE_SYNC_KO.txt').write_text('관리툴 새로고침: 서버에서 검증·배포된 최신 외부 순위와 획득 자료를 확인합니다. GitHub의 주기적 수집이 실패하면 기존 버전을 유지합니다. /비스의 아이템 재조회는 게임 정보만 확인합니다. 와우헤드 전문 가이드의 수동 검증 순위는 별도로 유지하며 ForeverWoW.gg 부위별 순위와 혼합하지 않습니다. 원천 구조 변화로 보류된 특성 및 현재 원천에서 수집되지 않은 부위는 이전 순위 표시와 기존 날짜를 유지합니다. 정상 수집 부위만 최신 순위로 표시합니다.\n','utf-8')
        toc=(folder/'ForeverBiSAudit.toc').read_text('utf-8')
        for eng in (lua51,luajit21):
            test_names=tuple(p.name for p in sorted((folder/'tests').glob('test_*.lua')))
            assert_ok({'test_ranked.lua','test_v090.lua','test_v0100.lua','test_wowhead_coverage.lua','test_raid.lua'}<=set(test_names),'current regression suites missing')
            for test in test_names:
                R=eng.LuaRuntime(unpack_returned_tuples=True);R.globals().ADDON_ROOT=str(folder)+'/'
                loader=R.eval('function(s) return assert(loadstring(s)) end')
                for line in toc.splitlines():
                    if line.strip().endswith('.lua'):loader((folder/line.strip()).read_text('utf-8'))
                R.execute(f"dofile(ADDON_ROOT..'tests/{test}')")
            rr,mm,ff,ss=load_package(folder,eng)
            assert_ok(rr==new and ss==stats,'cross-runtime production data mismatch')
            gg,mm=expanded_guides(folder,eng)
            assert_ok(gg==full_guides and mm==full_meta,'cross-runtime expanded guide data mismatch')
            print('PASS',eng.__name__,'all existing suites, curated guides, production data',flush=True)
        dest=root/'addons'/f'ForeverBiSAudit_Forever_v{version}_LiveDataSync.zip'
        assert_ok(not dest.exists(),'candidate exists')
        with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for p in sorted(folder.rglob('*')):
                if p.is_file():
                    info=zipfile.ZipInfo(PREFIX+p.relative_to(folder).as_posix(),(2026,12,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.create_system=3;info.external_attr=0o100644<<16;z.writestr(info,p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        with zipfile.ZipFile(dest) as z:assert_ok(z.testzip() is None,'ZIP CRC')
        base.unlink() # only candidate working tree; prior Release remains untouched
        state={'archive':dest.name,'sha256':sha(dest.read_bytes()),'version':version,'oldVersion':entry['version'],'oldSha256':entry['sha256'],'fingerprint':newfinger,'coverage':stats,'referenceRows':meta['rows'],'profiles':28,'freshProfiles':28-len(held),'heldProfiles':held,'retainedSlots':retained,'currentReferenceRows':meta['currentReferenceRows'],'retainedReferenceRows':meta['retainedReferenceRows'],'guideRows':len(full_guides)}
        (root/'bis-sync/live_candidate.json').write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n','utf-8')
        print('CANDIDATE',json.dumps(state,ensure_ascii=False,sort_keys=True),flush=True)
        return state

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=ROOT);a=p.parse_args();build(a.root.resolve())
if __name__=='__main__':main()
