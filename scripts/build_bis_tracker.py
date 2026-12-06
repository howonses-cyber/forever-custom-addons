import argparse, hashlib, json, pathlib, zipfile, re, tempfile, os
P='ForeverBiSAudit/'
OLD='0.10.8'; NEW='0.10.9'
OLD_SHA='64ba42507419166085546557ef982fdd51b93d2c40e92ff4aab08238069498e4'
OLD_ARCH='ForeverBiSAudit_Forever_v'+OLD+'_LiveDataSync.zip'
NEW_ARCH='ForeverBiSAudit_Forever_v'+NEW+'_LiveDataSync.zip'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def once(s,a,b):
    assert s.count(a)==1, 'patch anchor changed: '+a[:100]
    return s.replace(a,b,1)
def patch_files(files, assets, old=OLD, new=NEW):
    def edit(name,func):files[P+name]=func(files[P+name].decode('utf-8')).encode('utf-8')
    edit('Core.lua',lambda s:once(s,"B.version = '"+old+"'","B.version = '"+new+"'"))
    edit('ForeverBiSAudit.toc',lambda s:once(once(s,'## Version: '+old,'## Version: '+new),'UI.lua\n','UI.lua\nFarmTracker.lua\n'))
    def ui(s):
        s=once(s,"r.name:SetPoint('TOPRIGHT',r,'TOPRIGHT',-147,-5)","r.name:SetPoint('TOPRIGHT',r,'TOPRIGHT',-171,-5)")
        s=once(s,"r.source:SetPoint('TOPRIGHT',r,'TOPRIGHT',-9,-25)","r.source:SetPoint('TOPRIGHT',r,'TOPRIGHT',-31,-25)")
        s=once(s,"r.flag:SetPoint('TOPRIGHT',r,'TOPRIGHT',-7,-5)","r.flag:SetPoint('TOPRIGHT',r,'TOPRIGHT',-31,-5)\n r.farm=button(r,'□',22,22,function()if r.item and B.FarmToggle then B:FarmToggle(r.item) end end);r.farm:SetPoint('RIGHT',r,'RIGHT',-4,0)\n r.farm:SetScript('OnEnter',function(a)if GameTooltip then GameTooltip:SetOwner(a,'ANCHOR_RIGHT');GameTooltip:AddLine('파밍 목록에 추가 / 제거',1,.85,.45,true);GameTooltip:AddLine('체크하면 캐릭터별 목록에 즉시 저장됩니다.',.87,.91,.96,true);GameTooltip:Show() end end);r.farm:SetScript('OnLeave',function()if GameTooltip then GameTooltip:Hide() end end)")
        s=once(s,"row.flag:SetText(flag);row.flag:SetTextColor(red,g,b)","row.flag:SetText(flag);row.flag:SetTextColor(red,g,b)\n if row.farm and self.FarmHas then local saved=self:FarmHas(r);row.farm.label:SetText(saved and '✓' or '□');if saved then row.farm.label:SetTextColor(.55,.9,.68) else row.farm.label:SetTextColor(.7,.8,.9) end end")
        s=once(s," B.rankSourceButtons=sourceButtons", " if B.FarmSetMainButton then local farmBtn=button(frame,'파밍 목록 (0)',174,29,function()B:OpenFarmTracker();frame:Hide()end);farmBtn:SetPoint('LEFT',prior,'RIGHT',8,0);B:FarmSetMainButton(farmBtn);B:FarmUpdateMainButton() end\n B.rankSourceButtons=sourceButtons")
        s=once(s,"function B:RefreshRankDetail() if selected then setDetail(selected) end end", "function B:RefreshRankDetail() if selected then setDetail(selected) end end\n-- Preserve existing browsing filters when opening a saved target from another source.\nfunction B:ShowFarmItem(row)\n if not row then return end;if not self.db then self:Initialize() end\n if frame then frame:Show();self:RefreshUI(true);setDetail(row);self:RefreshRankVisuals() end\nend")
        # Make selected off-filter row show its own rank rather than current unrelated mode.
        s=once(s,"local function rankText(r) return B:RankLabel(r,B:RankMode(B.db.class,B.db.spec,B.db.rankMode)) end", "local function rankText(r) local mode=B:RankMode(B.db.class,B.db.spec,B.db.rankMode);if r.class~=B.db.class or r.spec~=B.db.spec or (mode=='wowf' and r.mode~='wowf') or (mode=='setup' and r.mode~='guide') then mode=r.mode end;return B:RankLabel(r,mode) end")
        s=once(s,"local collapsed={}","local collapsed={}\nlocal farmFocus=false")
        s=once(s,"if B.db.class~=player then detail.compare:SetText('다른 직업을 열람 중: 현재 착용 비교 생략');return end", "if B.db.class~=player or r.class~=B.db.class or r.spec~=B.db.spec then detail.compare:SetText('다른 직업/특성 장비: 현재 착용 비교 생략');return end")
        s=once(s,"else setDetail(self.item);B:RefreshRankVisuals() end end)","else farmFocus=false;setDetail(self.item);B:RefreshRankVisuals() end end)")
        s=once(s,"local nextSelected=found or (n>0 and rows[1].item or nil)","local nextSelected=found or (preserve and farmFocus and selected) or (n>0 and rows[1].item or nil);if not preserve then farmFocus=false end")
        s=once(s,"self:RefreshUI(true);setDetail(row);self:RefreshRankVisuals() end","self:RefreshUI(true);farmFocus=true;setDetail(row);self:RefreshRankVisuals() end")
        return s
    edit('UI.lua',ui)
    for name in ('FarmTracker.lua','tests/test_farm_tracker.lua','Docs/README_FARM_TRACKER_KO.txt'):
        f=assets/ pathlib.Path(name).name; files[P+name]=f.read_bytes()
    return files

def build(root, assets, base, expected_sha=OLD_SHA, old=OLD, new=NEW, write_candidate=True):
    assert sha(base)==expected_sha, 'unexpected source ZIP SHA-256'
    with zipfile.ZipFile(base) as z:
        assert z.testzip() is None
        names=z.namelist();assert len(names)==len(set(names)) and all(n.startswith(P) and '..' not in pathlib.PurePosixPath(n).parts and '\\' not in n for n in names)
        files={n:z.read(n) for n in names if not n.endswith('/')}
    original=files.copy();patch_files(files,assets,old,new)
    changed={n for n in original if files[n]!=original[n]}
    assert changed=={P+'UI.lua',P+'Core.lua',P+'ForeverBiSAudit.toc'},changed
    assert set(files)-set(original)=={P+'FarmTracker.lua',P+'tests/test_farm_tracker.lua',P+'Docs/README_FARM_TRACKER_KO.txt'}
    dest=base.with_name('ForeverBiSAudit_Forever_v'+new+'_LiveDataSync.zip')
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,data in sorted(files.items()):
            info=zipfile.ZipInfo(n,(2026,12,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.create_system=3;info.external_attr=0o100644<<16
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(dest) as z:
        assert z.testzip() is None
        for n,data in files.items():assert z.read(n)==data
    if write_candidate:
        from lupa import lua51,luajit21
        with tempfile.TemporaryDirectory() as t:
            with zipfile.ZipFile(dest) as z:z.extractall(t)
            folder=pathlib.Path(t)/P
            for eng in (lua51,luajit21):
                L=eng.LuaRuntime(unpack_returned_tuples=True)
                for f in sorted(folder.rglob('*.lua')):L.eval('function(p) assert(loadfile(p)) end')(str(f))
                for f in sorted((folder/'tests').glob('test_*.lua')):
                    R=eng.LuaRuntime(unpack_returned_tuples=True);R.globals().ADDON_ROOT=str(folder)+'/'
                    R.execute("dofile(ADDON_ROOT..'tests/"+f.name+"')")
                print('PASS',eng.__name__,'all six regression suites')
        catalog=json.loads((root/'catalog.json').read_text());entry=next(a for a in catalog['apps'] if a['id']=='forever-bi-saudit')
        assert entry['version']==OLD and entry['sha256']==OLD_SHA and entry['archive']==OLD_ARCH
        p=root/'bis-sync/live_candidate.json';p.parent.mkdir(exist_ok=True)
        # Preserve previous live-sync fingerprint and metrics for the next scheduled refresh.
        previous=json.loads(files[P+'Docs/LiveDataSync.json'].decode('utf-8'))
        candidate=dict(previous,archive=dest.name,version=new,sha256=sha(dest),oldVersion=old,oldSha256=expected_sha,change='farm-tracker')
        p.write_text(json.dumps(candidate,ensure_ascii=False,indent=2)+'\n','utf-8');base.unlink()
    print(dest,sha(dest),dest.stat().st_size);return dest
if __name__=='__main__':
    root=pathlib.Path(__file__).resolve().parents[1];assets=pathlib.Path(__file__).resolve().parent/'bis_tracker'
    parser=argparse.ArgumentParser();parser.add_argument('--local-base',type=pathlib.Path);parser.add_argument('--local-assets',type=pathlib.Path);a=parser.parse_args()
    if a.local_base:build(a.local_base.parent,a.local_assets,a.local_base,sha(a.local_base),old='0.10.6',new=NEW,write_candidate=False)
    else:build(root,assets,root/'addons'/OLD_ARCH)
