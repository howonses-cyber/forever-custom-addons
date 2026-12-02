#!/usr/bin/env python3
"""Promote the reviewed WOWF indexed snapshot without fetching mutable source data."""
from pathlib import Path
import base64,gzip,hashlib,json,zipfile,tempfile
from lupa import lua51,luajit21
ROOT=Path(__file__).resolve().parent.parent
sha=lambda b:hashlib.sha256(b).hexdigest()
BASE='ForeverBiSAudit_Forever_v0.10.2_LiveDataSync.zip'
DEST='ForeverBiSAudit_Forever_v0.10.3_LiveDataSync.zip'
EXPECTED='66b040725b846f8d8a69d3484637e0d121c0866126a89833a8c577de710c638f'
def main():
    old=next(x for x in json.loads((ROOT/'catalog.json').read_text())['apps'] if x['id']=='forever-bi-saudit')
    assert old['version']=='0.10.2' and old['archive']==BASE
    source=ROOT/'addons'/BASE
    patch=json.loads(gzip.decompress(base64.b64decode((ROOT/'scripts/bis_wowf_snapshot_delta.txt').read_text())))
    assert patch['targetSha256']==EXPECTED and old['sha256']==patch['baseSha256']==sha(source.read_bytes())
    with zipfile.ZipFile(source) as z:
        assert z.testzip() is None
        files={n:z.read(n) for n in z.namelist() if not n.endswith('/')}
    for n,p in patch['files'].items():
        assert n.startswith('ForeverBiSAudit/') and '..' not in Path(n).parts
        assert (sha(files[n]) if n in files else None)==p['before'],n
        if p.get('replace_version'):
            assert files[n].count(b'["version"]="0.10.2"')==1
            b=files[n].replace(b'["version"]="0.10.2"',b'["version"]="0.10.3"',1)
        else:b=p['text'].encode('utf-8')
        assert sha(b)==p['after'],n
        files[n]=b
    assert {n:sha(b) for n,b in files.items()}==patch['allFiles']
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)/'ForeverBiSAudit'
        for n,b in files.items():
            f=Path(temp)/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
        for eng in (lua51,luajit21):
            for f in sorted(folder.rglob('*.lua')):
                L=eng.LuaRuntime(unpack_returned_tuples=True)
                L.eval('function(p) assert(loadfile(p)) end')(str(f))
            for test in ('test_ranked.lua','test_v090.lua','test_v0100.lua','test_wowf.lua'):
                L=eng.LuaRuntime(unpack_returned_tuples=True)
                L.globals().ADDON_ROOT=str(folder)+'/'
                L.execute("dofile(ADDON_ROOT..'tests/"+test+"')")
            print('PASS',eng.__name__,'syntax and four suites')
    out=ROOT/'addons'/DEST
    assert not out.exists()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(files.items()):
            i=zipfile.ZipInfo(n,(2026,12,2,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(i,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None and {n:sha(z.read(n)) for n in z.namelist()}==patch['allFiles']
    assert sha(out.read_bytes())==EXPECTED,'deterministic ZIP mismatch'
    state={'archive':DEST,'sha256':EXPECTED,'version':'0.10.3','oldVersion':'0.10.2','oldSha256':old['sha256'],'wowfRows':777,'wowfProfiles':28,'wowfUnresolved':30,'wowfMode':'indexed snapshot, partial slot coverage, no live refresh'}
    (ROOT/'bis-sync/live_candidate.json').write_text(json.dumps(state,indent=2)+'\n')
    source.unlink()
    print('CANDIDATE',json.dumps(state))
if __name__=='__main__':main()
