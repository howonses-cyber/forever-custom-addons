"""Promote the exact verified Library ZIP; unrelated archives remain untouched."""
import base64, gzip, hashlib, json, pathlib, tempfile, zipfile
from lupa import lua51, luajit21
root=pathlib.Path(__file__).resolve().parents[1]
old=next(a for a in json.loads((root/'catalog.json').read_text())['apps'] if a['id']=='forever-bi-saudit')
assert old['version']=='0.10.11' and old['sha256']=='4ad6f1c8f643a2acd379489d660794d9399b5351aedda8e9af1d60d66d3541a6' and old['archive']=='ForeverBiSAudit_Forever_v0.10.11_LiveDataSync.zip' and old['folders']==['ForeverBiSAudit']
source=root/'addons'/old['archive']
base=source.read_bytes()
assert hashlib.sha256(base).hexdigest()==old['sha256']
delta=base64.b64decode((root/'scripts/bis_v0110_exact_delta.gz.b64').read_text().strip(),validate=True)
assert hashlib.sha256(delta).hexdigest()=='c2ca437d1dddb46830ffb1e15b37a73e9eeff836957e117f87a5e08ac7dfe399'
recipe=json.loads(gzip.decompress(delta))
pieces=[]
for x in recipe:
    if isinstance(x,list):
        assert len(x)==2 and all(type(n)==int for n in x) and 0<=x[0]<=len(base) and 0<=x[1]<=len(base)-x[0]
        pieces.append(base[x[0]:x[0]+x[1]])
    else:
        pieces.append(base64.b64decode(x,validate=True))
blob=b''.join(pieces)
assert len(blob)==655041 and hashlib.sha256(blob).hexdigest()=='0ba070e607454f09137c975767792bfca35874b39f0b044532b4c84390b2e86d'
p=root/'addons/ForeverBiSAudit_Forever_v0.11.0_LiveDataSync.zip'
assert not p.exists()
p.write_bytes(blob)
with tempfile.TemporaryDirectory() as td:
    with zipfile.ZipFile(p) as z:
        assert z.testzip() is None
        names=z.namelist()
        assert len(names)==len(set(names))==60
        assert all(n.startswith('ForeverBiSAudit/') and '..' not in pathlib.PurePosixPath(n).parts and '\\' not in n for n in names)
        assert '## Version: 0.11.0' in z.read('ForeverBiSAudit/ForeverBiSAudit.toc').decode().splitlines()
        with zipfile.ZipFile(source) as prior:
            for n in ['RankedData.lua','WowfData.lua','WowheadGuideData.lua','RankScores.lua','AcquisitionFacts.lua','AcquisitionSupplement.lua']:
                assert prior.read('ForeverBiSAudit/'+n)==z.read('ForeverBiSAudit/'+n),'Pre-raid source changed: '+n
        z.extractall(td)
    addon=pathlib.Path(td)/'ForeverBiSAudit'
    for eng in (lua51,luajit21):
        L=eng.LuaRuntime(unpack_returned_tuples=True)
        for f in sorted(addon.rglob('*.lua')): L.eval('function(p) assert(loadfile(p)) end')(str(f))
        tests=sorted((addon/'tests').glob('test_*.lua'))
        assert len(tests)==9 and (addon/'tests/test_raid.lua').exists()
        for f in tests:
            R=eng.LuaRuntime(unpack_returned_tuples=True)
            R.globals().ADDON_ROOT=str(addon)+'/'
            R.execute("dofile(ADDON_ROOT..'tests/"+f.name+"')")
        print('PASS',eng.__name__,'raid filters, all 28 profiles, original pre-raid and farming regressions')
source.unlink()
candidate={'archive':p.name,'version':'0.11.0','sha256':'0ba070e607454f09137c975767792bfca35874b39f0b044532b4c84390b2e86d','oldVersion':old['version'],'oldSha256':old['sha256'],'raidItems':153,'raidDropCandidates':146,'raidLinkedRewards':7,'profiles':28,'guideRows':1370,'coveragePolicy':'Raid loot candidate snapshot; only live Pawn Forever stat scores rank; pre-raid data unchanged.'}
(root/'bis-sync/live_candidate.json').write_text(json.dumps(candidate,ensure_ascii=False,indent=2)+'\n')
print('VERIFIED',candidate)
