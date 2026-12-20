import base64,gzip,hashlib,json,pathlib,tempfile,zipfile
from lupa import lua51,luajit21
sha=lambda b:hashlib.sha256(b).hexdigest()
old=next(a for a in json.load(open('catalog.json'))['apps'] if a['id']=='forever-bi-saudit')
assert old['version']=='0.11.8' and old['sha256']=='9c0be93f46bdb9afeba07cb01289e598a730d3cc99fa4307c14fdb5d9bdbc4d3'
original=pathlib.Path('addons')/old['archive']
raw=original.read_bytes()
assert sha(raw)==old['sha256']
recipe=json.loads(gzip.decompress(base64.b64decode(pathlib.Path('scripts/bis_v0119_tooltip_delta.json.gz.b64').read_text())))
assert recipe['oldSha']==sha(raw)
data=b''.join(raw[e[0]:e[0]+e[1]] if isinstance(e,list) else base64.b64decode(e) for e in recipe['entries'])
assert sha(data)==recipe['newSha']=='c4a08dc923928619d2cff24b0561c35c4ad0c1246ac18a9332980890da062ac8'
p=pathlib.Path('addons/ForeverBiSAudit_Forever_v0.11.9_LiveDataSync.zip')
p.write_bytes(data)
with tempfile.TemporaryDirectory() as tmp:
    with zipfile.ZipFile(p) as z,zipfile.ZipFile(original) as oz:
        assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
        assert all(n.startswith('ForeverBiSAudit/') and '..' not in pathlib.PurePosixPath(n).parts for n in z.namelist())
        changed={n for n in z.namelist() if n not in oz.namelist() or z.read(n)!=oz.read(n)}
        assert changed=={'ForeverBiSAudit/'+n for n in ['Core.lua','Events.lua','ForeverBiSAudit.toc','PawnBridge.lua','Tooltip.lua','tests/test_tooltip_performance.lua','Docs/TooltipPerformance_v0119.txt']}
        assert set(oz.namelist()).issubset(z.namelist())
        z.extractall(tmp)
    root=pathlib.Path(tmp)/'ForeverBiSAudit'
    for eng in (lua51,luajit21):
        L=eng.LuaRuntime(unpack_returned_tuples=True)
        for f in sorted(root.rglob('*.lua')): L.eval('function(p) assert(loadfile(p)) end')(str(f))
        for f in sorted((root/'tests').glob('test_*.lua')):
            R=eng.LuaRuntime(unpack_returned_tuples=True)
            R.globals().ADDON_ROOT=str(root)+'/'
            R.execute("dofile(ADDON_ROOT..'tests/"+f.name+"')")
        print('PASS',eng.__name__,'all regression tests')
candidate={'archive':p.name,'version':'0.11.9','sha256':sha(data),'oldVersion':old['version'],'oldSha256':old['sha256']}
pathlib.Path('bis-sync/live_candidate.json').write_text(json.dumps(candidate,indent=2)+'\n')
original.unlink()
