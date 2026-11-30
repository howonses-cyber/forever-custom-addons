#!/usr/bin/env python3
"""Rebuild reviewed V3.0.6 from exact V3.0.5 distribution."""
from pathlib import Path
import base64, gzip, hashlib, json, zipfile
ROOT=Path(__file__).resolve().parent.parent
OLD=ROOT/'addons/ForeverQuestGuide_Forever_v3.0.5_RouteCoverage.zip'
NEW=ROOT/'addons/ForeverQuestGuide_Forever_v3.0.6_PrerequisiteRoutes.zip'
def sha(data):return hashlib.sha256(data).hexdigest()
def main():
    assert sha(OLD.read_bytes())=='d8226477183ac00bcd11d24bbfc6432c7394a89153a1caa9652322c54e4929b2', 'baseline mismatch'
    packed=(ROOT/'scripts/quest_v3.0.6_delta.gz.b64').read_bytes()
    assert sha(packed)=='832dffe6bad43bf4799c89ff3927c844470ce5205a01f40815d705b13fa924b2', 'delta mismatch'
    delta=json.loads(gzip.decompress(base64.b64decode(packed)))
    prefix='ForeverDungeonQuestGuide/'
    with zipfile.ZipFile(OLD) as z:
        files={n[len(prefix):]:z.read(n) for n in z.namelist() if n.startswith(prefix) and not n.endswith('/')}
    for name,e in delta.items():
        assert not name.startswith('/') and '..' not in Path(name).parts,name
        if 'new' in e:data=base64.b64decode(e['new'])
        else:
            lines=files[name].splitlines(keepends=True)
            for a,b,patch in reversed(e['patch']):lines[a:b]=base64.b64decode(patch).splitlines(keepends=True)
            data=b''.join(lines)
        assert sha(data)==e['sha256'],name
        files[name]=data
    with zipfile.ZipFile(NEW,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(prefix+name,(2026,11,30,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    assert sha(NEW.read_bytes())=='78a9ff3710ba08e188e0fea1bf496363d1d6427e6e4dfafb5893365daf82a0f0', 'final package mismatch'
    print('BUILT',NEW.name,NEW.stat().st_size,sha(NEW.read_bytes()),flush=True)
if __name__=='__main__':main()
