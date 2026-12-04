"""Factual acquisition overlay. Never writes ranking data. Exact ID/name matching."""
import json,re
from pathlib import Path
REPO='wowsims/forever'
PIN='b86b62a3ca182b36b3bd89ec633afab6aa96c329'
PIN_BLOBS={'assets/database/db.json':'b63eb01f4dbd1ddfd48f9bcbe69fcc4f34ff519e','assets/database/leftover_db.json':'7df549521261b92326b55269dbde49eb90abe7ec'}
ZONE={1583:'검은바위 첨탑',1584:'검은바위 나락',1477:'가라앉은 사원',2017:'스트라솔름',2057:'스칼로맨스',2100:'마라우돈',2557:'혈투의 전장',1637:'오그리마',1537:'아이언포지',331:'잿빛 골짜기',1377:'실리더스',33:'가시덤불 골짜기',-364:'다크문 축제',16:'아즈샤라',618:'여명의 설원',16554:'검은아귀 요새'}
PROF={1:'연금술',2:'대장기술',3:'마법부여',4:'기계공학',5:'약초채집',6:'주문각인',8:'가죽세공',9:'채광',10:'무두질',11:'재봉술'}
SIDE={1:'Alliance',2:'Horde'}
def seq(t):return [v for k,v in sorted(t.items())] if isinstance(t,dict) else t or []
def norm(s):return re.sub(r'[^a-z0-9]','',str(s).lower())
def matches(row,name):
    return bool(norm(name)) and (norm(row['name'])==norm(name) or (row.get('variant') and row['name'].lower().startswith(name.lower()+' of ')))
def refresh_supplement(folder,q,engine,pin=None,docs=None):
    from bis_live_update import fetch,gitblob,lua_value,to_py
    if docs is None:
        commit=pin or json.loads(fetch(f'https://api.github.com/repos/{REPO}/git/ref/heads/master'))['object']['sha']
        assert re.fullmatch(r'[0-9a-f]{40}',commit)
        tree=json.loads(fetch(f'https://api.github.com/repos/{REPO}/git/trees/{commit}?recursive=1'))
        assert not tree.get('truncated')
        index={x['path']:x['sha'] for x in tree['tree'] if x['type']=='blob'}
        docs=[];blobs={}
        for p,expected in PIN_BLOBS.items():
            raw=fetch(f'https://raw.githubusercontent.com/{REPO}/{commit}/{p}')
            assert gitblob(raw)==index[p] and (commit!=PIN or index[p]==expected),p
            blobs[p]=index[p];docs.append(json.loads(raw))
    else:commit='local-test';blobs={}
    L=engine.LuaRuntime(unpack_returned_tuples=True);B=L.table();G=L.table()
    load=L.eval('function(p,b) return assert(loadfile(p))("BiS",b) end')
    for n in ('RankedData.lua','WowfData.lua','AcquisitionSupplement.lua'):
        if (folder/n).exists():load(str(folder/n),B)
    if q:
        for n in ('KoreanGameData.lua','KoreanPlaces.lua'):
            if (q/n).exists():load(str(q/n),G)
    old=to_py(B.acquisitionSupplement) if B.acquisitionSupplement else {}
    ko=to_py(G.koGameNames) if G.koGameNames else {};en=to_py(G.enGameNames) if G.enGameNames else {};translations=to_py(G.koTextReplacements) if G.koTextReplacements else {}
    items={};npcs={};zones={}
    for doc in reversed(docs):
        for r in doc['items']:items[r['id']]=r
        for r in doc.get('npcs',[]):npcs[r['id']]=r
        for r in doc.get('zones',[]):zones[r['id']]=r
    def kname(kind,id,name):
        if norm(en.get(kind,{}).get(id,''))==norm(name) and norm(name):return ko.get(kind,{}).get(id,name)
        return translations.get(name,name)
    def zone(id):
        name=zones.get(id,{}).get('name','')
        return ZONE.get(id) or kname('zone',id,name) or ''
    def npc(id,name=None):return kname('npc',id,name or npcs.get(id,{}).get('name',''))
    rows={}
    for catalog in (B.catalog,B.wowfCatalog):
        if catalog:
            for i in range(1,len(catalog)+1):
                row=to_py(catalog[i]);rows.setdefault(row['itemId'],[]).append(row)
    out={};matched=0
    for id,rr in sorted(rows.items()):
        item=items.get(id);prior=old.get(id,{})
        if prior and not any(matches(row,prior['en']) for row in rr):prior={}
        if not item or not any(matches(row,item.get('name','')) for row in rr):
            if prior:out[id]=prior
            continue
        matched+=1
        fact={'en':item['name'],'source':'WoWSims Forever 공개 DB (서버 실제 개방 별도 확인)','url':f'https://github.com/{REPO}/blob/master/assets/database/db.json'}
        icon=item.get('icon','');quality=item.get('quality')
        if re.fullmatch(r'[A-Za-z0-9_-]+',icon or ''):fact['icon']=icon
        if isinstance(quality,int) and 0<=quality<=7:fact['quality']=quality
        routes=[]
        def add(kind,text,side=None,details=None):
            x={'kind':kind,'text':text}
            if side:x['side']=side
            if details:x['details']=details
            if x not in routes:routes.append(x)
        for s in item.get('sources',[]):
            if 'drop' in s:
                d=s['drop'];nid=d.get('npcId');z=zone(d.get('zoneId'));n=npc(nid)
                if n:add('drop','드롭: '+(' / '.join(x for x in (z,n) if x))+f' (#{nid})')
                elif z:add('drop','전리품: '+z+' (우두머리 미확보)')
            if 'quest' in s:
                d=s['quest'];qid=d.get('id');n=d.get('name');z=zone(d.get('zoneId'))
                if qid and n:add('quest','퀘스트 보상: '+' / '.join(x for x in (z,kname('quest',qid,n)) if x)+f' (#{qid})',SIDE.get(d.get('faction')))
            if 'soldBy' in s:
                d=s['soldBy'];nid=d.get('npcId');z=zone(d.get('zoneId'));n=npc(nid,d.get('npcName'))
                if n:
                    special=nid in (230317,230319)
                    add('vendor',('T0.5 연계·교환: ' if special else '판매·교환 NPC: ')+' / '.join(x for x in (z,n) if x)+f' (#{nid})',SIDE.get(d.get('faction')))
            if 'crafted' in s:
                d=s['crafted'];prof=PROF.get(d.get('profession'));spell=d.get('spellId')
                if prof and spell:add('craft',f'제작: {prof} · 제작법 #{spell}')
        # Preserve curated exact-ID routes, never replace them with less detailed rows.
        oldroutes=seq(prior.get('routes'))
        if prior.get('preferred'):
            fact.update(prior)
            fact['routes']=oldroutes
        else:
            if not routes and oldroutes:
                fact['routes']=oldroutes;fact['source']=prior.get('source',fact['source']);fact['url']=prior.get('url',fact['url'])
            else:fact['routes']=routes[:24]
            if not fact.get('icon') and prior.get('icon'):fact['icon']=prior['icon']
            if not fact.get('quality') and prior.get('quality'):fact['quality']=prior['quality']
            sides={x.get('side') for x in fact['routes']}
            if {'Alliance','Horde'}<=sides:fact['side']='Both'
        out[id]=fact
    content='local _,B=...\nB.acquisitionSupplement={\n'+''.join(f' [{id}]={lua_value(r)},\n' for id,r in sorted(out.items()))+'}\n'
    (folder/'AcquisitionSupplement.lua').write_text(content,'utf-8')
    return {'commit':commit,'blobs':blobs,'rankRows':sum(map(len,rows.values())),'rankIds':len(rows),'matchedIds':matched,'supplementIds':len(out),'supplementRouteIds':sum(bool(seq(x.get('routes'))) for x in out.values())}

def audit(folder,engine):
    L=engine.LuaRuntime(unpack_returned_tuples=True);B=L.table();load=L.eval('function(p,b) return assert(loadfile(p))("BiS",b) end')
    for n in ('RankedData.lua','WowfData.lua','AcquisitionFacts.lua','AcquisitionSupplement.lua','Acquisition.lua','RankedRuntime.lua'):
        if (folder/n).exists():load(str(folder/n),B)
    L.globals().B=B
    return {k:dict(v.items()) for k,v in L.eval('''function() local result={} for i,c in ipairs({B.catalog,B.wowfCatalog}) do local missing,ids=0,{} for _,r in ipairs(c) do if B:AcquisitionEvidence(r)=='missing' then missing=missing+1;ids[r.itemId]=true end end local n=0 for _ in pairs(ids) do n=n+1 end result[i==1 and 'existing' or 'wowf']={rows=#c,missingRows=missing,missingIds=n} end return result end''')().items()}
