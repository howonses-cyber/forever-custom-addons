"""One-time verified V0.10.5 -> V0.10.6 repair; publish via existing catalog workflow."""
import base64,gzip,json,tempfile,zipfile,hashlib
from pathlib import Path
from bis_live_update import read_zip,sha,norg_fetch,load_package,assert_ok,PREFIX,ID
from bis_acquisition_supplement import refresh_supplement,audit,PIN
from lupa import lua51,luajit21
ROOT=Path(__file__).resolve().parent.parent

def main():
    cat=json.loads((ROOT/'catalog.json').read_text());apps={x['id']:x for x in cat['apps']};entry=apps[ID]
    assert entry['version']=='0.10.5' and entry['sha256']=='30e27df274abdbb435be33f29856662794349f2c97797a295fcd4f717cdb68d0'
    base,data=read_zip(ROOT,entry,PREFIX)
    _,qd=read_zip(ROOT,apps['forever-dungeon-quest-guide'],'ForeverDungeonQuestGuide/')
    patch=json.loads(gzip.decompress(base64.b64decode((ROOT/'scripts/bis_reliability_patch.txt').read_text())))
    assert patch['baseline']==entry['sha256']
    with tempfile.TemporaryDirectory() as temp:
        w=Path(temp);folder=w/'ForeverBiSAudit';folder.mkdir();q=w/'qguide';q.mkdir();norg=w/'norg';norg.mkdir()
        for p,b in data.items():dst=folder/p;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(b)
        before=audit(folder,lua51)
        for p,v in patch['files'].items():
            dst=folder/p;assert '..' not in Path(p).parts and not Path(p).is_absolute()
            assert (sha(dst.read_bytes()) if dst.exists() else None)==v['before'],p
            dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(v['text'].encode('utf-8'));assert sha(dst.read_bytes())==v['after'],p
        for p in ('KoreanGameData.lua','KoreanPlaces.lua','SourceFactsData.lua'):(q/p).write_bytes(qd[p])
        # Rebuild acquisition facts over ALL rank rows, retaining prior paths when source loses coverage.
        commit,blobs=norg_fetch(norg)
        extractor=(ROOT/'scripts/extract_bis_acquisition_v0100.lua').read_text('utf-8')
        guard="assert(stats.ids==1149 and stats.rows==4408 and stats.matched>900 and stats.paths>800,'source coverage unexpectedly low')"
        assert guard in extractor
        extractor=extractor.replace(guard,"assert(stats.ids>0 and stats.rows>0 and stats.matched>=stats.ids*.85 and stats.paths>=stats.ids*.80,'source coverage unexpectedly low')")
        # The legacy extractor only counts RankedData. This repair also covers WOWF.
        anchor="chunk(addon..'/RankedData.lua')('Bis',B)"
        assert anchor in extractor
        extractor=extractor.replace(anchor,anchor+"\nchunk(addon..'/WowfData.lua')('Bis',B)\nfor _,r in ipairs(B.wowfCatalog or {}) do B.catalog[#B.catalog+1]=r end",1)
        old,oldmeta,oldfacts,oldstats=load_package(folder,lua51)
        L=lua51.LuaRuntime(unpack_returned_tuples=True);L.globals().arg=L.table_from([str(folder),str(norg),str(q),str(folder/'AcquisitionFacts.lua'),str(folder/'Docs/AcquisitionAudit_Live.tsv')]);L.execute(extractor)
        new,newmeta,newfacts,stats=load_package(folder,lua51)
        assert old==new and oldmeta==newmeta
        assert stats['rows']==before['existing']['rows']+before['wowf']['rows'] and stats['paths']>=oldstats['paths']*.90
        lost=[i for i,x in oldfacts.items() if x.get('kinds') and not newfacts.get(i,{}).get('kinds')]
        assert len(lost)<=max(3,int(oldstats['paths']*.03)),lost
        # Preserve old factual paths for lost IDs with exact identity, never rank changes.
        if lost:
            from bis_live_update import lua_value,norm
            prev={i:x for i,x in oldfacts.items() if i in lost and (i not in newfacts or norm(newfacts[i].get('en',''))==norm(x.get('en','')))}
            with (folder/'AcquisitionFacts.lua').open('a',encoding='utf-8') as f:
                for i,x in prev.items():f.write(f'\nB.acquisitionFacts[{i}]={lua_value(x)}\n')
        sup=refresh_supplement(folder,q,lua51,pin=PIN)
        after=audit(folder,lua51)
        assert sum(x['missingRows'] for x in after.values())<sum(x['missingRows'] for x in before.values()),(before,after)
        assert sup['rankRows']==stats['rows']
        for p in ('RankedData.lua','RankScores.lua','WowfData.lua'):assert (folder/p).read_bytes()==data[p],p
        report={'version':'0.10.6','before':before,'after':after,'supplement':sup,'norgannonCommit':commit,'norgannonBlobs':blobs,'retainedPriorPaths':lost,'note':'Rank data unchanged; missing source paths remain explicitly marked; Pawn native cache retry and verified passive MP5 fallback; no live game test.'}
        (folder/'Docs/AcquisitionReliability.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
        live=folder/'Docs/LiveDataSync.json'
        if live.exists():
            d=json.loads(live.read_text());d['version']='0.10.6';d['reliability']=report;live.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n','utf-8')
        for eng in (lua51,luajit21):
            for f in sorted(folder.rglob('*.lua')):eng.LuaRuntime().eval('function(p) assert(loadfile(p)) end')(str(f))
            for test in ('test_ranked.lua','test_v090.lua','test_v0100.lua','test_wowf.lua','test_reliability.lua'):
                L=eng.LuaRuntime(unpack_returned_tuples=True);L.globals().ADDON_ROOT=str(folder)+'/';L.execute(f"dofile(ADDON_ROOT..'tests/{test}')")
            assert audit(folder,eng)==after
            print('PASS',eng.__name__,'syntax, five suites, exact ranking preservation',flush=True)
        version='0.10.6';out=ROOT/'addons'/f'ForeverBiSAudit_Forever_v{version}_LiveDataSync.zip';assert not out.exists()
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for p in sorted(folder.rglob('*')):
                if p.is_file():
                    info=zipfile.ZipInfo(PREFIX+p.relative_to(folder).as_posix(),(2026,12,5,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.create_system=3;info.external_attr=0o100644<<16;z.writestr(info,p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        with zipfile.ZipFile(out) as z:
            assert z.testzip() is None
            assert '## Version: 0.10.6' in z.read(PREFIX+'ForeverBiSAudit.toc').decode().splitlines()
            assert all(n.startswith(PREFIX) and '..' not in Path(n).parts for n in z.namelist())
        state={'archive':out.name,'version':version,'sha256':sha(out.read_bytes()),'oldVersion':entry['version'],'oldSha256':entry['sha256'],'reliability':report}
        (ROOT/'bis-sync/live_candidate.json').write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n','utf-8');base.unlink()
        print('RELIABILITY',json.dumps(report,ensure_ascii=False),flush=True)
        print('CANDIDATE',out.name,state['sha256'],flush=True)
if __name__=='__main__':main()
