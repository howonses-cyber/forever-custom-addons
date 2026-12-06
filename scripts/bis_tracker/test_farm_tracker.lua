local root=assert(ADDON_ROOT)
local B={};SlashCmdList={};local checks=0
local function ck(v,m) checks=checks+1;assert(v,m) end
local function load(n) assert(loadfile(root..n))('ForeverBiSAudit',B) end
-- Run actual UI code with deterministic frame, bag and equipment mocks.
local methods,objects={},{}
local function obj(parent,kind)
 local o=setmetatable({parent=parent,kind=kind,shown=true,scripts={},events={},children={},w=530,h=400,x=0,y=0,vscroll=0},{__index=function(_,k)return methods[k] or function()end end})
 if parent then parent.children[#parent.children+1]=o end;objects[#objects+1]=o;return o
end
function methods:SetScript(k,f) self.scripts[k]=f end
function methods:GetScript(k)return self.scripts[k]end
function methods:SetSize(w,h)self.w=w;self.h=h end
function methods:SetWidth(w)self.w=w end
function methods:SetHeight(h)self.h=h end
function methods:GetWidth()return self.w end
function methods:GetHeight()return self.h end
function methods:SetPoint(a,b,c,x,y)self.x=x or 0;self.y=y or 0 end
function methods:GetPoint()return 'CENTER',UIParent,'CENTER',self.x,self.y end
function methods:GetCenter()return 960+(self.x or 0),540+(self.y or 0) end
function methods:SetVerticalScroll(n)self.vscroll=n end
function methods:GetVerticalScroll()return self.vscroll end
function methods:SetText(v)self.labelText=v end
function methods:GetText()return self.labelText or '' end
function methods:Show()local old=self.shown;self.shown=true;if not old and self.scripts.OnShow then self.scripts.OnShow(self) end end
function methods:Hide()local old=self.shown;self.shown=false;if old and self.scripts.OnHide then self.scripts.OnHide(self)end end
function methods:IsShown()return self.shown end
function methods:CreateTexture()return obj(self,'texture')end
function methods:CreateFontString()return obj(self,'font')end
function methods:GetParent()return self.parent end
function methods:StartSizing()self.sizing=true end
function methods:StartMoving()self.moving=true end
function methods:StopMovingOrSizing()self.sizing=false;self.moving=false end
function methods:RegisterEvent(e)self.events=self.events or {};self.events[e]=true end
function CreateFrame(k,n,p)local o=obj(p,k);if n then _G[n]=o end;return o end
UIParent=obj();UIParent:SetSize(1920,1080);UISpecialFrames={};GameTooltip=obj();local bag,equip={},{}
UnitClass=function()return '주술사','SHAMAN'end;UnitFactionGroup=function()return 'Alliance'end
GetInventoryItemID=function(_,slot)return equip[slot]end
C_Item={GetItemCount=function(id)return bag[id] or 0 end,GetItemInfo=function(id)return '장비'..id,'item:'..id,3,60,50,nil,nil,nil,'INVTYPE_HEAD',123 end,GetItemIconByID=function()return 123 end}
load('Core.lua');load('Specs.lua');load('RankedRuntime.lua');load('UI.lua');load('FarmTracker.lua')
local function row(id,slot,source,mode,name)
 return {class='SHAMAN',spec='enhancement',slot=slot,name=name or 'Item '..id,itemId=id,rank=1,sourceKo=source,status='reference',faction='Both',mode=mode or 'reference'}
end
local a=row(101,'Neck','드롭: 스트라솔름 / 우두머리 A');local b=row(102,'Feet','드롭: 스트라솔름 / 우두머리 B');local c=row(103,'Head','퀘스트 보상: 탤런의 꿈');local d=row(104,'Shoulder','스칼로맨스 · 라스');local v=row(105,'Finger','드롭: 나락','reference','Ring of Magic');v.variant=true
local v2=row(105,'Finger','드롭: 나락','reference','Ring of Power');v2.variant=true
local cross=row(101,'Neck','드롭: 스트라솔름 / 우두머리 A','wowf')
B.catalog={a,b,c,d,v,v2};B.wowfCatalog={cross};B.ResolveEquipLocation=function()return 'INVTYPE_HEAD'end;B.VerifiedEquipPercent=function()return {comparedName='현재 착용',pct=2.5}end
B.db={class='SHAMAN',spec='enhancement',showLocked=false,showUnknown=true,showTooltip=true,ui={x=0,y=0},rankSource='reference',rankMode='reference'}
B:BuildUI();B:Open();ck(B.frame:IsShown(),'main UI opens');ck(B:FarmCount()==0,'initial empty');ck(B.rankRows[1].farm~=nil,'actual list check button')
local mainrow=B.rankRows[1];local selected=mainrow.item;mainrow.farm:GetScript('OnClick')(mainrow.farm);ck(B:FarmHas(selected),'main checkbox saves');ck(mainrow.farm.label:GetText()=='✓','check rendered');mainrow.farm:GetScript('OnClick')(mainrow.farm);ck(not B:FarmHas(selected),'uncheck removes')
ck(B:FarmToggle(a) and B:FarmToggle(b) and B:FarmToggle(c) and B:FarmToggle(d),'add multiple targets');ck(B:FarmHas(cross),'same item across source recognized');ck(B:FarmCount()==4,'no duplicate across tab');ck(B:FarmToggle(v) and B:FarmToggle(v2),'separate variants');ck(B:FarmCount()==6,'variant keys distinct')
local rows,total,done=B:FarmRows();ck(total==6 and done==0 and #rows==6,'initial progress');ck(rows[1].row.itemId==103,'slot order');bag[101]=1;equip[8]=102;bag[105]=1
rows,total,done=B:FarmRows();ck(done==2 and #rows==4,'auto bag and equip and no variant false positive');B:FarmMark(B:FarmKey(v));rows,total,done=B:FarmRows();ck(done==3 and #rows==3,'manual variant completed');B:FarmDB().pendingOnly=false;rows,total,done=B:FarmRows();ck(#rows==6 and done==3,'all mode');B:FarmDB().sort='source';rows=B:FarmRows();local groups={};for _,r in ipairs(rows)do if r.row.itemId==101 or r.row.itemId==102 then groups[#groups+1]=r.group end end;ck(groups[1]==groups[2] and groups[1]=='스트라솔름','same dungeon group')
local old=B.db;local saved=B:FarmDB();local fresh=row(101,'Neck','드롭: 새 획득처 / 변경된 보스');B.catalog={fresh,b,c,d,v,v2};rows=B:FarmRows();local target;for _,r in ipairs(rows)do if r.row.itemId==101 then target=r end end;ck(target.source:find('새 획득처',1,true),'refresh source without losing saved item')
B.catalog={b,c,d,v,v2};B.wowfCatalog={};rows=B:FarmRows();for _,r in ipairs(rows)do if r.row.itemId==101 then target=r end end;ck(target.stale and target.source==a.sourceKo,'retired row retains snapshot')
B:OpenFarmTracker();ck(B.farmFrame and B.farmFrame:IsShown(),'tracker opens');ck(B.farmFrame:GetWidth()==350 and B.farmFrame:GetHeight()==320,'default size');ck(saved.shown==true,'open state stored')
B.frame:Hide();ck(B.farmFrame:IsShown(),'independent from main frame');B.farmFrame:SetSize(260,150);B.farmFrame:GetScript('OnSizeChanged')(B.farmFrame);B.farmFrame:SetPoint('CENTER',UIParent,'CENTER',250,-100)
SlashCmdList.FOREVERBISFARM('');ck(not B.farmFrame:IsShown() and not saved.shown,'slash closes');ck(saved.ui.width==260 and saved.ui.height==150 and saved.ui.x==250 and saved.ui.y==-100,'size and position stored');SlashCmdList.FOREVERBISAUDIT('track');ck(B.farmFrame:IsShown(),'secondary slash opens')
local seenEvent=false;for _,o in ipairs(objects)do if o.events and o.events.BAG_UPDATE_DELAYED and o.scripts.OnUpdate then seenEvent=true;bag[101]=0;o.scripts.OnEvent(o,'BAG_UPDATE_DELAYED');o.scripts.OnUpdate(o,.3) end end;ck(seenEvent,'event frame registered');rows,total,done=B:FarmRows();ck(done==2,'bag change updates')
B:ShowFarmItem(c);ck(B.frame:IsShown() and B.detail.title:GetText()=='장비103','click opens actual detail');ck(B.db.class==old.class and B.db.rankSource=='reference','browsing source preserved');B:FarmRemove(B:FarmKey(v));ck(B:FarmCount()==5,'remove target');ck(B:FarmHas(v2),'other variant preserved');B.db={class='SHAMAN',spec='enhancement',farmTracker=saved};ck(B:FarmCount()==5,'persisted DB reloaded');ck(B:FarmDB().sort=='source' and B:FarmDB().pendingOnly==false,'saved filters')
print('PASS farm tracker UI, persistence and source/ownership assertions: '..checks)
