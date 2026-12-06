#!/usr/bin/env python3
"""Promote exact reviewed BiS V0.10.10 bytes from the pinned V0.10.9 baseline."""
import base64, gzip, hashlib, json, pathlib, tempfile, zipfile
from lupa import lua51, luajit21
ROOT=pathlib.Path(__file__).resolve().parents[1]
PREFIX='ForeverBiSAudit/'
OLD='0.10.9'
NEW='0.10.10'
OLD_SHA='a15540385ac59fabe9ba45ae7db870fd13d5e93e85f8c14981be900f5c7a1106'
NEW_SHA='79321695596e529fbadd035a1a12b76d443d26ea96b27861273bbf00604398ed'
def sha(b): return hashlib.sha256(b).hexdigest()
def archive(v): return 'ForeverBiSAudit_Forever_v'+v+'_LiveDataSync.zip'
def verify(p):
    with zipfile.ZipFile(p) as z:
        assert z.testzip() is None
        names=z.namelist()
        assert len(names)==len(set(names)) and all(n.startswith(PREFIX) and '..' not in pathlib.PurePosixPath(n).parts and '\\' not in n for n in names)
        return {n:z.read(n) for n in names}
def main():
    cat=json.loads((ROOT/'catalog.json').read_text('utf-8'))
    e=next(a for a in cat['apps'] if a['id']=='forever-bi-saudit')
    assert (e['version'],e['sha256'],e['archive'])==(OLD,OLD_SHA,archive(OLD))
    base=ROOT/'addons'/archive(OLD); raw=base.read_bytes(); assert sha(raw)==OLD_SHA
    delta=json.loads(gzip.decompress(base64.b64decode((ROOT/'scripts/bis_acquisition_v01010_delta.b64').read_text('ascii'),validate=True)))
    assert delta['baseSha']==OLD_SHA and delta['newSha']==NEW_SHA
    buf=[]
    for v in delta['segments']:
        if isinstance(v,list):
            start,size=v; assert 0<=start<=len(raw) and 0<=size<=len(raw)-start
            buf.append(raw[start:start+size])
        else:
            buf.append(base64.b64decode(v,validate=True))
    result=b''.join(buf);assert sha(result)==NEW_SHA
    dest=ROOT/'addons'/archive(NEW);assert not dest.exists();dest.write_bytes(result)
    a=verify(base);b=verify(dest)
    assert not (set(a)-set(b))
    assert set(b)-set(a)=={PREFIX+'Docs/README_ACQUISITION_WINGS_KO.txt',PREFIX+'tests/test_acquisition_wings.lua'}
    assert {n for n in a if a[n]!=b[n]}=={PREFIX+n for n in ('Acquisition.lua','Core.lua','ForeverBiSAudit.toc','RankedRuntime.lua','UI.lua')}
    assert '## Version: '+NEW in b[PREFIX+'ForeverBiSAudit.toc'].decode().splitlines()
    with tempfile.TemporaryDirectory() as t:
        with zipfile.ZipFile(dest) as z:z.extractall(t)
        folder=pathlib.Path(t)/PREFIX
        for engine in (lua51,luajit21):
            L=engine.LuaRuntime(unpack_returned_tuples=True)
            for f in sorted(folder.rglob('*.lua')):L.eval('function(p) assert(loadfile(p)) end')(str(f))
            for f in sorted((folder/'tests').glob('test_*.lua')):
                R=engine.LuaRuntime(unpack_returned_tuples=True);R.globals().ADDON_ROOT=str(folder)+'/'
                R.execute("dofile(ADDON_ROOT..'tests/"+f.name+"')")
            print('PASS',engine.__name__,'all regression suites',flush=True)
    p=ROOT/'bis-sync/live_candidate.json';p.parent.mkdir(exist_ok=True)
    previous=json.loads(b[PREFIX+'Docs/LiveDataSync.json'].decode('utf-8'))
    candidate=dict(previous,archive=dest.name,version=NEW,sha256=NEW_SHA,oldVersion=OLD,oldSha256=OLD_SHA,change='acquisition-wings')
    p.write_text(json.dumps(candidate,ensure_ascii=False,indent=2)+'\n','utf-8')
    base.unlink()
    print('VERIFIED',dest.name,NEW_SHA,flush=True)
if __name__=='__main__':main()
