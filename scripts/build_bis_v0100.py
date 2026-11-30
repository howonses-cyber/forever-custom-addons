#!/usr/bin/env python3
"""Build reviewed BiS 0.10.0 from exact published baseline and pinned factual sources."""
from pathlib import Path
import base64, gzip, hashlib, json, zipfile, tempfile, urllib.request, subprocess, shutil, os
from lupa import lua51, luajit21
ROOT=Path(__file__).resolve().parent.parent
BASE=ROOT/'addons/ForeverBiSAudit_Forever_v0.9.0_GuideRanks_KoreanAcquisition.zip'
QUEST=ROOT/'addons/ForeverQuestGuide_Forever_v3.0.7_PreparationGroups.zip'
DEST=ROOT/'addons/ForeverBiSAudit_Forever_v0.10.0_AcquisitionRefresh.zip'
BASE_SHA='7bf0ddd6a27880057b8fe8bd19059ef1cc7e52c64ba379142ff9a805eb9498bc'
QUEST_SHA='2eaac681e74ab4b707011f902633c835c32c0f86c13d792d32ac822eb053838c'
DELTA_SHA='1a7aac5237b648e1ddc0ecefa69e1b2db9e56dbaa67efc76c5a7ee09ea1fd2d6'
COMMIT='d3d144a8b2d32ae7fb6a0390141f35b3aa55d216'
BLOBS={'items':'5a9527ac6718925b4623b7507aba0f3213822d68','npcs':'0acd9d74b62480c29b4a36bf73c8acb3a2bef271','objects':'8e4104207c2f5664e07187fe8c1fefe8973f4487','quests':'34fc2aea8a2788627a93918f40e8032eaa233e6b','recipes':'9cbe3aee61b4b6b03f6acc00b3df92422d35b19e','world':'1083de0ce1a800b9f5ff639be54012e595d54725'}
PREFIX='ForeverBiSAudit/'
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def fetch(url,path):
    path.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(['curl','--fail','--location','--retry','2','--max-time','120','--silent','--show-error',url,'-o',str(path)],check=True)
    return path.read_bytes()
def get_baseline(path,expected):
    if not path.exists():fetch('https://github.com/howonses-cyber/forever-custom-addons/releases/download/addons-r100091-run46428007521-try1/'+path.name,path)
    assert sha(path.read_bytes())==expected,('baseline',path.name)
def main():
    get_baseline(BASE,BASE_SHA);get_baseline(QUEST,QUEST_SHA)
    packed=(ROOT/'scripts/bis_v0100_delta.gz.b64').read_bytes();assert sha(packed)==DELTA_SHA,'patch integrity'
    delta=json.loads(gzip.decompress(base64.b64decode(packed)))
    with tempfile.TemporaryDirectory(prefix='bis0100-') as tmp:
        work=Path(tmp);addon=work/'ForeverBiSAudit';addon.mkdir();qguide=work/'qguide';qguide.mkdir();norg=work/'norg';norg.mkdir()
        with zipfile.ZipFile(BASE) as z:
            assert z.testzip() is None and all(n.startswith(PREFIX) and '..' not in Path(n).parts for n in z.namelist())
            data={n[len(PREFIX):]:z.read(n) for n in z.namelist() if not n.endswith('/')}
        for name,entry in delta.items():
            assert not name.startswith('/') and '..' not in Path(name).parts
            b=base64.b64decode(entry['new']);assert sha(b)==entry['sha256'],name;data[name]=b
        for name,b in data.items():
            p=addon/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        with zipfile.ZipFile(QUEST) as z:
            for name in ('KoreanGameData.lua','KoreanPlaces.lua','SourceFactsData.lua'):
                (qguide/name).write_bytes(z.read('ForeverDungeonQuestGuide/'+name))
            # preserve attribution for the place-name dictionary used by the extraction.
            for name in z.namelist():
                if 'KOREAN_PLACES_SOURCES' in name and name.endswith('.txt'):
                    (addon/'Docs/PlaceNames_SOURCE.txt').write_bytes(z.read(name));break
        for kind,expected in BLOBS.items():
            b=fetch(f'https://raw.githubusercontent.com/zmarotrix/NorgannonDB/{COMMIT}/data/{kind}.lua',norg/'data'/f'{kind}.lua');assert blob(b)==expected,(kind,blob(b))
        for name in ('LICENSE','NOTICE.md'):
            fetch(f'https://raw.githubusercontent.com/zmarotrix/NorgannonDB/{COMMIT}/{name}',addon/'Docs'/('NorgannonDB_'+name+'.txt'))
        report=addon/'Docs/AcquisitionAudit_v0100.tsv'
        L=lua51.LuaRuntime(unpack_returned_tuples=True)
        L.globals().arg=L.table_from([str(addon),str(norg),str(qguide),str(addon/'AcquisitionFacts.lua'),str(report)])
        L.execute((ROOT/'scripts/extract_bis_acquisition_v0100.lua').read_text())
        L.execute("B={};assert(loadfile(arg[1]..'/RankedData.lua'))('Bis',B);assert(loadfile(arg[1]..'/AcquisitionFacts.lua'))('Bis',B)")
        stats={str(k):v for k,v in L.globals().B.acquisitionStats.items()}
        print('AUDIT STATS',json.dumps(stats,sort_keys=True),flush=True)
        docs={"source":"NorgannonDB 1.9 and corrected QuestieDB item/NPC/quest facts, plus independently reviewed Wowhead item pages","norgannon_commit":COMMIT,"blobs":BLOBS,"quest_guide_sha256":QUEST_SHA,"source_item_pages":["https://www.wowhead.com/forever/item=272411","https://www.wowhead.com/forever/ko/item=12709"],"coverage":stats,"limitations":["Data sources include community sightings, Classic fallback and unpublished server data. Relationship evidence is not a guarantee of live availability, prices or drop chances.","No rank recalculation or stat simulation. No HTTP requests from the game client.","Exact ID and base English name verification; unknown paths remain visible with direct lookup link.","Factual relationship subset; source data license and credits included. No upstream addon code shipped."]}
        (addon/'Docs/AcquisitionProvenance_v0100.json').write_text(json.dumps(docs,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
        (addon/'Docs/README_V0100_KO.txt').write_text('V0.10.0 — /비스, /fbis, /bisf\n아이템 재조회: 현재 필터의 고유 ID만 요청하고 완료/대기/미응답 개수를 표시합니다. 게임 클라이언트 자료를 조회하며 외부 사이트를 실시간 호출하지 않습니다.\n획득 경로와 추천 순위 출처를 별도 링크로 분리합니다. NorgannonDB/QuestieDB 자료는 클래식 보완 정보가 섞여 있어 실제 서버 개방을 보증하지 않습니다.\n획득 정보 누락과 ID 불일치 기록은 AcquisitionAudit_v0100.tsv에 포함합니다. 기존 전문 가이드 순위 및 Pawn 비교를 유지합니다.\n',encoding='utf-8')
        toc=(addon/'ForeverBiSAudit.toc').read_text();assert '## Version: 0.10.0' in toc
        for mod in (lua51,luajit21):
            for test in ('test_ranked.lua','test_v090.lua','test_v0100.lua'):
                R=mod.LuaRuntime(unpack_returned_tuples=True)
                R.globals().ADDON_ROOT=str(addon)+'/'
                loader=R.eval('function(s) return assert(loadstring(s)) end')
                for line in toc.splitlines():
                    if line.strip().endswith('.lua'):loader((addon/line.strip()).read_text())
                R.execute(f"dofile(ADDON_ROOT..'tests/{test}')")
            R=mod.LuaRuntime(unpack_returned_tuples=True);R.globals().ADDON_ROOT=str(addon)+'/'
            result=R.execute("local B={};for _,n in ipairs({'RankedData.lua','RankScores.lua','AcquisitionFacts.lua','Acquisition.lua'}) do assert(loadfile(ADDON_ROOT..n))('Bis',B) end;local n,m=0,0;for _,r in ipairs(B.catalog) do if B:AcquisitionFact(r) then n=n+1 end;if B:RankHasAcquisition(r) then m=m+1 end end;return #B.catalog,n,m,B.acquisitionStats.paths,B.rankedMeta.sourceScores")
            assert result[0]==4408 and result[1]>=3500 and result[2]>=4000 and result[3]>=800 and result[4]>0,result
            print('PASS production data',mod.__name__,result,flush=True)
        # Deterministic package with exact paths. Do not remove baseline until publish checks pass.
        with zipfile.ZipFile(DEST,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for p in sorted(addon.rglob('*')):
                if not p.is_file():continue
                info=zipfile.ZipInfo(PREFIX+p.relative_to(addon).as_posix(),(2026,12,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.create_system=3;info.external_attr=0o100644<<16
                z.writestr(info,p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        with zipfile.ZipFile(DEST) as z:
            assert z.testzip() is None and all(n.startswith(PREFIX) and '..' not in Path(n).parts for n in z.namelist())
        print('BUILT',DEST.name,DEST.stat().st_size,sha(DEST.read_bytes()),flush=True)
if __name__=='__main__':main()
