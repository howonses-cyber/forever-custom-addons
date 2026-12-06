"""Promote the exact reviewed V0.10.11 Library package, without re-scraping."""
import base64, gzip, hashlib, json, pathlib, tempfile, zipfile
from lupa import lua51, luajit21
ROOT=pathlib.Path(__file__).resolve().parents[1]
OLD="79321695596e529fbadd035a1a12b76d443d26ea96b27861273bbf00604398ed"
NEW="4ad6f1c8f643a2acd379489d660794d9399b5351aedda8e9af1d60d66d3541a6"
def sha(b): return hashlib.sha256(b).hexdigest()
a=next(x for x in json.loads((ROOT/'catalog.json').read_text())['apps'] if x['id']=='forever-bi-saudit')
assert a['version']=='0.10.10' and a['sha256']==OLD and a['folders']==['ForeverBiSAudit']
src=ROOT/'addons'/a['archive']
base=src.read_bytes()
assert sha(base)==OLD
delta=json.loads(gzip.decompress(base64.b64decode((ROOT/'scripts/bis_wowhead_v01011_delta.b64').read_bytes())))
assert delta['baseSha']==OLD and delta['newSha']==NEW
chunks=[]
for s in delta['segments']:
    if isinstance(s,list):
        i,n=s
        assert isinstance(i,int) and isinstance(n,int) and 0<=i<=i+n<=len(base)
        chunks.append(base[i:i+n])
    else:
        chunks.append(base64.b64decode(s,validate=True))
b=b''.join(chunks)
assert len(b)==645771 and sha(b)==NEW
name='ForeverBiSAudit_Forever_v0.10.11_LiveDataSync.zip'
out=ROOT/'addons'/name
with tempfile.TemporaryDirectory() as td:
    tmp=pathlib.Path(td)
    p=tmp/name
    p.write_bytes(b)
    with zipfile.ZipFile(p) as z:
        assert z.testzip() is None and len(z.namelist())==56 and len(set(z.namelist()))==56
        assert all(n.startswith('ForeverBiSAudit/') and '..' not in pathlib.PurePosixPath(n).parts and '\\' not in n for n in z.namelist())
        assert '## Version: 0.10.11' in z.read('ForeverBiSAudit/ForeverBiSAudit.toc').decode().splitlines()
        z.extractall(tmp)
    root=tmp/'ForeverBiSAudit'
    for engine in (lua51,luajit21):
        L=engine.LuaRuntime(unpack_returned_tuples=True)
        for f in sorted(root.rglob('*.lua')):
            L.eval('function(p) assert(loadfile(p)) end')(str(f))
        for f in sorted((root/'tests').glob('test_*.lua')):
            R=engine.LuaRuntime(unpack_returned_tuples=True)
            R.globals().ADDON_ROOT=str(root)+'/'
            R.execute("dofile(ADDON_ROOT..'tests/"+f.name+"')")
        print('PASS',engine.__name__,'all eight regression suites')
    c=json.loads((root/'Docs/WowheadCoverage.json').read_text())
    assert len(c['coverage'])==28 and sum(v['rows'] for v in c['coverage'].values())==1370
    assert c['coverage']['SHAMAN:elemental']['slots']==16 and c['coverage']['SHAMAN:restoration']['slots']==16
out.write_bytes(b)
assert sha(out.read_bytes())==NEW
src.unlink()
candidate={'archive':name,'version':'0.10.11','sha256':NEW,'oldVersion':a['version'],'oldSha256':a['sha256'],'guideProfiles':28,'guideRows':1370,'coveragePolicy':'Partial original guide coverage; no inferred ranks or item IDs.'}
(ROOT/'bis-sync/live_candidate.json').write_text(json.dumps(candidate,ensure_ascii=False,indent=2)+'\n')
print('VERIFIED',name,NEW)
