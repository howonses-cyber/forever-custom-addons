#!/usr/bin/env python3
"""Reconstruct reviewed reward patch and generate an attributed, pinned facts-only cache."""
from pathlib import Path
import argparse, base64, concurrent.futures, gzip, hashlib, json, math, re, urllib.request, zipfile, csv, io
ROOT=Path(__file__).resolve().parent.parent
OLD='ForeverQuestGuide_Forever_v3.0.1_SourceCoverage.zip'
NEW='ForeverQuestGuide_Forever_v3.0.2_OfflineRewards.zip'
OLD_SHA='3527fff6cf16ef47f615e89ac8e5122919404215d0a85c1a646db0cd73004d5a'
PREFIX='ForeverDungeonQuestGuide/'
PIN='58ca87ef508e58bdf2b548f69d5609b75dd4bab7'
BUILDS=['71139','71091','71037','70959','70938','70888','70862','70840','70790','70532']
TIERS={1:10,2:25,3:50,4:75,5:100,6:150,7:200}
def digest(b):return hashlib.sha256(b).hexdigest()
def is_int(x):return isinstance(x,int) and not isinstance(x,bool)
def positive(x):return is_int(x) and x>0
def fetch(build):
    b='1.60.1.'+build
    url=f'https://raw.githubusercontent.com/JIVESCORP/eg-link-output-wowf/{PIN}/data/wowf/{b}/quests.enUS.json'
    req=urllib.request.Request(url,headers={'User-Agent':'ForeverQuestGuide factual-reference-build/3.0.2'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req,timeout=60) as r: raw=r.read(30_000_001)
            assert len(raw)<30_000_001
            d=json.loads(raw);m=d['meta'];assert m['clientBuild']==b and m['product']=='wowf' and m['dataset']=='quests' and m['license']=='CC BY 4.0'
            assert isinstance(d['quests'],dict) and d['quests']
            print('SOURCE',b,len(d['quests']),digest(raw),flush=True)
            return b,d['quests'],digest(raw)
        except Exception as e:
            if attempt==2:raise
            print('retry pinned dataset',b,type(e).__name__,flush=True)
def lua(v):
    if isinstance(v,bool):return 'true' if v else 'false'
    if isinstance(v,str):return '"'+v.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n').replace('\r','\\r').replace('\t','\\t')+'"'
    if isinstance(v,(int,float)) and not isinstance(v,bool):
        assert math.isfinite(v);return str(v)
    if isinstance(v,list):return '{'+','.join(lua(x) for x in v)+'}'
    if isinstance(v,dict):return '{'+','.join('['+lua(k)+']='+lua(x) for k,x in sorted(v.items()))+'}'
    raise TypeError(type(v))
def items(rows):
    out=[]
    for item in rows or []:
        assert isinstance(item,dict)
        iid,count=item.get('itemId'),item.get('count')
        if positive(iid) and positive(count):out.append({'id':iid,'count':count})
    return out
def rewards(build,q):
    r=q.get('rewards')
    if not isinstance(r,dict) or not isinstance(q.get('title'),str) or not q['title'].strip():return None
    out={'name':q['title'],'build':build,'choices':items(r.get('choices')),'fixed':items(r.get('items'))}
    if positive(r.get('money')):out['money']=r['money']
    if r.get('xpDifficulty')==0:out['xpNone']=True
    rep=[]
    for a in r.get('reputation',[]):
        fid=a.get('factionId');tier=a.get('tier');override=a.get('override')
        if not positive(fid):continue
        val=override/100 if is_int(override) and override!=0 else TIERS.get(tier)
        rep.append([fid,val] if val is not None else [fid])
    if rep:out['rep']=rep
    currencies=[[a['currencyId'],a['amount']] for a in r.get('currencies',[]) if positive(a.get('currencyId')) and positive(a.get('amount'))]
    if currencies:out['currencies']=currencies
    spells=[]
    for sid in [r.get('spellId')]+[x.get('spellId') for x in r.get('displaySpells',[])]:
        if positive(sid) and sid not in spells:spells.append(sid)
    if spells:out['spells']=spells
    return out

def generate(files):
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: snapshots=list(pool.map(fetch,BUILDS))
    facts={};sources=[]
    for b,rows,sha in snapshots:
        sources.append({'build':b,'sha256':sha,'rows':len(rows)})
        for sid,q in rows.items():
            if not sid.isdigit():continue
            iid=int(sid)
            if iid<=0 or iid in facts:continue
            row=rewards(b,q)
            if row:facts[iid]=row
    assert len(facts)>5000
    assert facts[97327]['money']==24300 and facts[97327]['rep']==[[576,150]]
    assert facts[96246]['rep']==[[576,100]] and facts[96246]['xpNone'] and 'money' not in facts[96246]
    assert len(facts[92065]['choices'])==4 and not facts[92065]['fixed']
    out=['-- Facts from Efficient Games (https://efficient.games), CC BY 4.0, modified; see Docs/RewardSources_v302.md.','local _,G=...','G.rewardFacts={}']
    # separate functions avoid Lua 5.1 constants/instruction limits
    ordered=sorted(facts.items())
    for i in range(0,len(ordered),80):
        out.append('do local function fill(t)')
        out.extend(f't[{qid}]={lua(row)}' for qid,row in ordered[i:i+80]);out.append('end fill(G.rewardFacts) end')
    files[PREFIX+'RewardFactsData.lua']=('\n'.join(out)+'\n').encode()
    source=files[PREFIX+'SourceFactsData.lua'].decode()
    qpart=source.split('G.sourceFacts.quest={}',1)[1].split('G.sourceFacts.npc={}',1)[0]
    eligible={int(m.group(1)) for m in re.finditer(r'^t\[(\d+)\]=\{(?!\["excluded"\]=true)',qpart,re.M)}
    # Count eligible guide IDs only; runtime checks ID/name match before display.
    metrics={'server_records':len(facts),'current_build':sum(r['build']=='1.60.1.71139' for r in facts.values()),'older_build_fallback':sum(r['build']!='1.60.1.71139' for r in facts.values()),'guide_ids_with_cache':len(eligible&facts.keys()),'guide_ids_without_cache':len(eligible-facts.keys()),'choice_quests':sum(bool(r['choices']) for r in facts.values()),'fixed_quests':sum(bool(r['fixed']) for r in facts.values()),'money_quests':sum('money' in r for r in facts.values()),'reputation_quests':sum(bool(r.get('rep')) for r in facts.values()),'spell_quests':sum(bool(r.get('spells')) for r in facts.values()),'currency_quests':sum(bool(r.get('currencies')) for r in facts.values())}
    print('REWARD_COVERAGE',json.dumps(metrics,sort_keys=True),flush=True)
    files[PREFIX+'Docs/RewardCoverage_v302.json']=(json.dumps({'pin':PIN,'sources':sources,'metrics':metrics,'no_server_cache_ids':sorted(eligible-facts.keys())},ensure_ascii=False,indent=2)+'\n').encode()

def main():
    p=argparse.ArgumentParser();p.add_argument('--base',type=Path,default=ROOT/'addons'/OLD);p.add_argument('--delta',type=Path,default=ROOT/'scripts'/'quest_v3.0.2_delta.gz.b64');p.add_argument('--out',type=Path,default=ROOT/'addons'/NEW);a=p.parse_args()
    assert digest(a.base.read_bytes())==OLD_SHA,'incorrect base'
    d=json.loads(gzip.decompress(base64.b64decode(a.delta.read_bytes())))
    with zipfile.ZipFile(a.base) as z:files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
    for n,b in d.items():
        assert n.startswith(PREFIX) and '..' not in Path(n).parts and '\\' not in n,n
        if 'new' in b:files[n]=base64.b64decode(b['new'])
        else:
            lines=files[n].splitlines(keepends=True);parts=[];last=0
            for start,end,replacement in b['patch']:
                assert last<=start<=end<=len(lines),n
                parts.extend(lines[last:start]);parts.append(base64.b64decode(replacement));last=end
            parts.extend(lines[last:]);files[n]=b''.join(parts)
        assert digest(files[n])==b['sha'],n
    generate(files)
    assert b'## Version: 3.0.2' in files[PREFIX+'ForeverDungeonQuestGuide.toc']
    a.out.parent.mkdir(parents=True,exist_ok=True);tmp=a.out.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(files.items()):
            zi=zipfile.ZipInfo(n,(2026,1,1,0,0,0));zi.compress_type=zipfile.ZIP_DEFLATED;zi.create_system=3;zi.external_attr=0o100644<<16
            z.writestr(zi,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(tmp) as z:
        assert z.testzip() is None and set(z.namelist())==set(files) and all(z.read(n)==b for n,b in files.items())
    tmp.replace(a.out);print('Quest Guide verified',a.out.name,'files',len(files),'bytes',a.out.stat().st_size,'sha256',digest(a.out.read_bytes()),flush=True)
if __name__=='__main__':main()
