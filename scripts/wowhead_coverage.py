#!/usr/bin/env python3
"""Read-only source probe for all WoW Forever BiS profiles. Never publishes a ZIP.

Retrieve public guide HTML with ordinary HTTP; fail closed on access failure,
missing gear tables, ambiguous item identity or missing equipment sections.
No alternate rankings are invented. No raw guide HTML is saved.
"""
from __future__ import annotations
import argparse, concurrent.futures, datetime, hashlib, json, re, sys, urllib.request, urllib.parse
from pathlib import Path
from bs4 import BeautifulSoup

CLASSES={
 'WARRIOR':('arms','fury','protection'), 'PALADIN':('holy','protection','retribution'),
 'HUNTER':('beast-mastery','marksmanship','survival'), 'ROGUE':('assassination','combat','subtlety'),
 'PRIEST':('discipline','holy','shadow'), 'SHAMAN':('elemental','enhancement','restoration'),
 'MAGE':('arcane','fire','frost'), 'WARLOCK':('affliction','demonology','destruction'),
 'DRUID':('balance','feral-cat','feral-bear','restoration'),
}
BASE='https://www.wowhead.com/forever/guide/classes/'
PROFILES={f'{cl}:{sp}':BASE+cl.lower()+'/'+({'feral-cat':'feral/bis-gear-dps','feral-bear':'feral/bis-gear-tank'}.get(sp,sp+'/bis-gear')) for cl,ss in CLASSES.items() for sp in ss}
CORE={'Head','Neck','Shoulder','Back','Chest','Wrist','Hands','Waist','Legs','Feet','Finger','Trinket'}
SLOT_PATTERNS=[('TwoHand',r'\btwo[ -]?hand(?:ed)?\b|\b2h\b'),('OffHand',r'\boff[ -]?hands?\b|\bshields?\b'),('MainHand',r'\bmain[ -]?hands?\b|\bone[ -]?hand(?:ed)?\b|\b1h\b'),('Relic',r'\brelics?\b|\btotems?\b|\bidols?\b|\blibrams?\b'),('Ranged',r'\branged\b|\bwands?\b'),('Head',r'\bhead\b|\bhelms?\b'),('Neck',r'\bneck\b|\bnecklaces?\b'),('Shoulder',r'\bshoulders?\b'),('Back',r'\bback\b|\bcloaks?\b'),('Chest',r'\bchest\b'),('Wrist',r'\bwrists?\b|\bbracers?\b'),('Hands',r'\bhands?\b|\bgloves?\b'),('Waist',r'\bwaist\b|\bbelts?\b'),('Legs',r'\blegs?\b|\bleggings\b'),('Feet',r'\bfeet\b|\bboots?\b'),('Finger',r'\brings?\b|\bfingers?\b'),('Trinket',r'\btrinkets?\b'),('WeaponUnresolved',r'\bweapons?\b')]

def slot_of(s):
    s=s.lower().strip()
    if re.search(r'\b(?:main[ -]?hand|one[ -]?hand)\b.*\b(?:two[ -]?hand|off[ -]?hand)\b',s):return 'WeaponUnresolved'
    for k,p in SLOT_PATTERNS:
        if re.search(p,s):return k
    return None

def txt(el):return ' '.join(el.get_text(' ',strip=True).split())
def item_links(cell):
    rows=[];seen=set()
    for a in cell.select('a[href]'):
        href=a.get('href','');u=urllib.parse.urlsplit(urllib.parse.urljoin('https://www.wowhead.com/forever/',href))
        if u.hostname not in ('wowhead.com','www.wowhead.com'):continue
        m=re.search(r'/forever/(?:[a-z]{2}/)?item=(\d+)(?:/|$)',u.path)
        if not m:
            # Relative links inside a verified Forever guide may omit the product prefix.
            m=re.fullmatch(r'/?item=(\d+)(?:/[^?#]*)?',href.split('?')[0].split('#')[0])
        if not m:continue
        i=int(m.group(1));name=txt(a)
        if i<=0 or (i,name) in seen:continue
        seen.add((i,name));rows.append({'itemId':i,'name':name})
    return rows

def parse(profile,url,html):
    soup=BeautifulSoup(html,'html.parser')
    title=txt(soup.title) if soup.title else ''
    cls,sp=profile.split(':');tokens={'feral-cat':'feral','feral-bear':'feral','beast-mastery':'beast mastery'}
    expected=tokens.get(sp,sp)
    identity=title.lower()
    errors=[];unresolved=[];slots=set();records=[];setups=[];seen=set();rank_tables=0;setup_tables=0;section='';other_tables=0
    if 'forever' not in identity or cls.lower() not in identity or expected not in identity or not re.search(r'best.in.slot|\bbis\b',identity):errors.append('page identity mismatch')
    if sp=='feral-cat' and 'dps' not in identity:errors.append('feral damage role mismatch')
    if sp=='feral-bear' and 'tank' not in identity:errors.append('feral tank role mismatch')
    # Read headings and tables in page order. Never parse enchant/crafting table as ranked gear.
    for el in soup.find_all(['h2','h3','h4','h5','table']):
        if el.name!='table':
            section=txt(el);continue
        if el.find_parent('table'):continue
        trs=el.find_all('tr');header=None;idx={}
        for n,tr in enumerate(trs[:4]):
            cells=tr.find_all(['td','th'],recursive=False);keys=[txt(c).lower() for c in cells]
            if 'rank' in keys and 'item' in keys and 'source' in keys:
                header=n;idx={'kind':'rank','grade':keys.index('rank'),'item':keys.index('item'),'source':keys.index('source')};break
            if 'slot' in keys and 'name' in keys and 'source' in keys:
                header=n;idx={'kind':'setup','slot':keys.index('slot'),'item':keys.index('name'),'source':keys.index('source')};break
        if header is None:continue
        kind=idx['kind'];slot=slot_of(section)
        if kind=='rank':rank_tables+=1
        else:setup_tables+=1
        for rownum,tr in enumerate(trs[header+1:],header+2):
            cells=tr.find_all(['td','th'],recursive=False)
            if not cells or all(not txt(c) for c in cells):continue
            if len(cells)<=max(v for v in idx.values() if isinstance(v,int)):
                unresolved.append({'table':kind,'section':section,'row':rownum,'reason':'cell layout'});continue
            actual=slot_of(txt(cells[idx['slot']])) if kind=='setup' else slot
            items=item_links(cells[idx['item']]);grade=txt(cells[idx['grade']]) if kind=='rank' else None
            if kind=='rank' and not grade:grade=''
            if not actual or actual=='WeaponUnresolved':
                unresolved.append({'table':kind,'section':section,'row':rownum,'reason':'unresolved equipment slot'});continue
            if not items or any(not i['name'] for i in items):
                unresolved.append({'table':kind,'section':section,'row':rownum,'reason':'missing exact item ID/name'});continue
            if kind=='rank' and not grade:
                unresolved.append({'table':kind,'section':section,'row':rownum,'reason':'missing source grade'});continue
            for item in items:
                # Keep rank table grades in their source form, including conditional labels.
                # No ranking inference from order, descriptions or alternative source.
                record={'slot':actual,'itemId':item['itemId'],'name':item['name'],'grade':grade,'table':kind,'tableIndex':rank_tables if kind=='rank' else setup_tables,'row':rownum}
                key=(kind,record['tableIndex'],actual,item['itemId'],grade)
                if key in seen:continue
                seen.add(key)
                if kind=='rank':records.append(record);slots.add(actual)
                else:setups.append(record)
    missing=sorted(CORE-slots)
    if missing:errors.append('missing ranked core equipment sections')
    if not slots.intersection({'MainHand','TwoHand'}):errors.append('missing ranked weapon section')
    if cls in ('SHAMAN','DRUID','PALADIN') and 'Relic' not in slots:errors.append('missing ranked relic section (check source heading)')
    if not records:errors.append('no ranked rows')
    if unresolved:errors.append('unresolved table rows; review required')
    return {'profile':profile,'url':url,'title':title,'htmlSha256':hashlib.sha256(html).hexdigest(),'rankTableCount':rank_tables,'setupTableCount':setup_tables,'rankRows':len(records),'setupRows':len(setups),'slots':sorted(slots),'missingCoreSlots':missing,'errors':errors,'unresolved':unresolved,'items':records,'setups':setups,'status':'ready_for_review' if not errors else 'held'}

def fetch(profile,url):
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'ForeverBiSAudit coverage verification','Accept':'text/html'})
        with urllib.request.urlopen(req,timeout=25) as r:
            final=urllib.parse.urlsplit(r.geturl());wanted=urllib.parse.urlsplit(url)
            if final.hostname not in ('www.wowhead.com','wowhead.com') or final.path.rstrip('/')!=wanted.path.rstrip('/'):raise ValueError('unexpected source redirect')
            html=r.read(8_000_001)
        if not html or len(html)>8_000_000:raise ValueError('invalid source response length')
        return parse(profile,url,html)
    except Exception as e:return {'profile':profile,'url':url,'status':'held','errors':[f'{type(e).__name__}: {str(e)[:250]}'],'rankRows':0,'setupRows':0,'slots':[],'missingCoreSlots':sorted(CORE),'unresolved':[],'items':[],'setups':[]}

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--workers',type=int,default=2);a=p.parse_args()
    assert 1<=a.workers<=3
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as ex:
        rows=list(ex.map(lambda x:fetch(*x),sorted(PROFILES.items())))
    report={'schema':1,'mode':'verification only, no publication','checkedUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'profilesExpected':len(PROFILES),'profilesReviewable':sum(x['status']=='ready_for_review' for x in rows),'profilesHeld':sum(x['status']=='held' for x in rows),'profiles':rows}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    for r in rows:print(r['profile'],r['status'],r['rankRows'],r['setupRows'],','.join(r['errors'])[:250],flush=True)
    print('coverage',report['profilesReviewable'],'/',report['profilesExpected'],flush=True)
    return 0 if report['profilesHeld']==0 else 2
if __name__=='__main__':sys.exit(main())
