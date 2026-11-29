"""Reconstruct the reviewed quest guide and extract pinned factual references."""
from pathlib import Path
import argparse, base64, gzip, hashlib, json, subprocess, tempfile, zipfile
ROOT=Path(__file__).resolve().parent.parent
OLD='ForeverQuestGuide_Forever_v3.0.0_AllDungeons.zip'
NEW='ForeverQuestGuide_Forever_v3.0.1_SourceCoverage.zip'
OLD_SHA='0c5db7fd7600dbe629f67157a51a1c1048873bc68922798da3a1a27e45c28cda'
PINS={'questie':'46d104c6a783afb088b25ff2fd335e04af51a266','everything':'0917ef65f1c5519072ba3b394449a89c70f46ea8','norgannon':'d3d144a8b2d32ae7fb6a0390141f35b3aa55d216'}
def digest(b):return hashlib.sha256(b).hexdigest()
p=argparse.ArgumentParser();p.add_argument('--base',type=Path,default=ROOT/'addons'/OLD);p.add_argument('--delta',type=Path,default=ROOT/'scripts'/'quest_v3.0.1_delta.gz.b64');p.add_argument('--out',type=Path,default=ROOT/'addons'/NEW);p.add_argument('--sources',type=Path,required=True);a=p.parse_args()
sources=a.sources.resolve()
for key,sha in PINS.items():
    assert subprocess.check_output(['git','-C',str(sources/key),'rev-parse','HEAD'],text=True).strip()==sha,key
assert digest(a.base.read_bytes())==OLD_SHA,'incorrect base'
d=json.loads(gzip.decompress(base64.b64decode(a.delta.read_bytes())))
with zipfile.ZipFile(a.base) as z: files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
for n,b in d.items():
    assert n.startswith('ForeverDungeonQuestGuide/') and '..' not in Path(n).parts and '\\' not in n,n
    if 'new' in b:files[n]=base64.b64decode(b['new'])
    else:
        lines=files[n].splitlines(keepends=True);parts=[];last=0
        for start,end,replacement in b['patch']:
            assert last<=start<=end<=len(lines),n
            parts.extend(lines[last:start]);parts.append(base64.b64decode(replacement));last=end
        parts.extend(lines[last:]);files[n]=b''.join(parts)
    assert digest(files[n])==b['sha'],n
assert b'## Version: 3.0.1' in files['ForeverDungeonQuestGuide/ForeverDungeonQuestGuide.toc']
with tempfile.TemporaryDirectory(prefix='quest301-') as tmp:
    stage=Path(tmp);addon=stage/'ForeverDungeonQuestGuide'
    for name,data in files.items():
        path=stage/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    lua=sources/'questie/tools/lua-binary/linux-x64/lua'
    subprocess.run([str(lua),str(ROOT/'scripts/quest301/extract_facts.lua'),str(addon),str(sources/'everything'),str(sources/'norgannon'),str(addon/'SourceFactsData.lua'),str(addon/'Docs/SourceCoverage_v301.csv')],cwd=sources/'questie',check=True)
    for name in ('SourceFactsData.lua','Docs/SourceCoverage_v301.csv'):
        data=(addon/name).read_bytes();assert len(data)>1000,name;files['ForeverDungeonQuestGuide/'+name]=data
    a.out.parent.mkdir(parents=True,exist_ok=True);temp=a.out.with_suffix('.tmp')
    with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(files.items()):
            zi=zipfile.ZipInfo(n,(2026,1,1,0,0,0));zi.compress_type=zipfile.ZIP_DEFLATED;zi.create_system=3;zi.external_attr=0o100644<<16
            z.writestr(zi,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(temp) as z:
        assert z.testzip() is None and set(z.namelist())==set(files) and all(z.read(n)==b for n,b in files.items())
    temp.replace(a.out)
print('Quest Guide verified',a.out.name,'files',len(files),'bytes',a.out.stat().st_size,'sha256',digest(a.out.read_bytes()))
