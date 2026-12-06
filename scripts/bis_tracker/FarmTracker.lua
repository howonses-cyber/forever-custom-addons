local _, B = ...
-- A character-local wish list. Keep IDs and original identity separate from mutable ranks.
local MAX = 200
local function bounded(n, lo, hi, fallback)
 n=tonumber(n);if not n or n~=n or n==math.huge or n==-math.huge then n=fallback end
 return math.max(lo,math.min(hi,n))
end
local function key(row)
 if type(row)~='table' or type(row.itemId)~='number' or row.itemId<=0 or row.itemId%1~=0 or type(row.slot)~='string' or type(row.name)~='string' then return nil end
 return row.slot..':'..row.itemId..':'..((B:RankIsVariant(row) and row.name) or '')
end
local function copy(v,depth)
 if type(v)=='string' or type(v)=='number' or type(v)=='boolean' then return v end
 if type(v)~='table' or depth<=0 then return nil end
 local out={};for k,x in pairs(v) do if type(k)=='number' or type(k)=='string' then out[k]=copy(x,depth-1) end end;return out
end
function B:FarmDB()
 if not self.db then return nil end
 local d=self.db.farmTracker
 if type(d)~='table' then d={};self.db.farmTracker=d end
 if type(d.items)~='table' then d.items={} end
 if type(d.ui)~='table' then d.ui={} end
 if d.sort~='source' then d.sort='slot' end
 if type(d.pendingOnly)~='boolean' then d.pendingOnly=true end
 d.ui.width=bounded(d.ui.width,260,700,350);d.ui.height=bounded(d.ui.height,150,720,320)
 d.ui.alpha=bounded(d.ui.alpha,.35,1,.82)
 return d
end
function B:FarmKey(row) return key(row) end
function B:FarmHas(row)
 local d=self:FarmDB();local k=key(row);return d and k and type(d.items[k])=='table' or false
end
local function count(d) local n=0;for k,v in pairs(d.items) do if type(k)=='string' and type(v)=='table' and key(v.row)==k then n=n+1 end end;return n end
function B:FarmCount() local d=self:FarmDB();return d and count(d) or 0 end
function B:FarmToggle(row)
 local d=self:FarmDB();local k=key(row);if not d or not k then return false end
 if d.items[k] then d.items[k]=nil else
  if count(d)>=MAX then if self.Print then self.Print('파밍 목록은 최대 '..MAX..'개까지 저장할 수 있습니다.') end;return false end
  d.items[k]={row=copy(row,5),manual=false}
 end
 if self.RefreshFarmTracker then self:RefreshFarmTracker() end
 if self.RefreshRankVisuals then self:RefreshRankVisuals() end
 return true
end
-- Prefer the originally selected rank source, but re-read current acquisition data.
-- A removed rank entry remains a saved target, never silently lost.
local cacheCatalog,cacheWowf,index
local function current(r)
 if cacheCatalog~=B.catalog or cacheWowf~=B.wowfCatalog or not index then
  cacheCatalog,cacheWowf,index=B.catalog,B.wowfCatalog,{}
  for _,catalog in ipairs({B.catalog or {},B.wowfCatalog or {}}) do
   for _,entry in ipairs(catalog) do local k=key(entry);if k then local a=index[k] or {};index[k]=a;a[#a+1]=entry end end
  end
 end
 local best,score=nil,-1
 for _,v in ipairs(index[key(r)] or {}) do
  if v.name==r.name and (v.faction==r.faction or v.faction=='Both' or not v.faction or not r.faction) then
   local s=(v.mode==r.mode and 8 or 0)+(v.class==r.class and 4 or 0)+(v.spec==r.spec and 2 or 0)+(v.faction==r.faction and 1 or 0)
   if s>score then best,score=v,s end
  end
 end
 return best or r, not best
end
function B:FarmMark(k)
 local d=self:FarmDB();local e=d and d.items[k];if type(e)~='table' or key(e.row)~=k then return false end
 e.manual=not e.manual;self:RefreshFarmTracker();return true
end
function B:FarmRemove(k)
 local d=self:FarmDB();if not d or not d.items[k] then return false end
 d.items[k]=nil;self:RefreshFarmTracker();if self.RefreshRankVisuals then self:RefreshRankVisuals() end;return true
end
local function group(source)
 local s=source
 for _,prefix in ipairs({'드롭','전리품','상인','판매·교환 NPC','퀘스트 보상','퀘스트','제작','교환','공용 전리품 후보','Drop','Vendor','Quest'}) do
  local a=prefix..': ';local b=prefix..' · '
  if s:sub(1,#a)==a then s=s:sub(#a+1);break elseif s:sub(1,#b)==b then s=s:sub(#b+1);break end
 end
 return s:match('^(.-) / ') or s:match('^(.-) · ') or s
end
function B:FarmRows()
 local d=self:FarmDB();local rows,total,done={},0,0;if not d then return rows,total,done end
 local slotIndex={};for i,s in ipairs(self.slotOrder or {}) do slotIndex[s]=i end
 for k,e in pairs(d.items) do
  if type(e)=='table' and key(e.row)==k then
   total=total+1;local row,stale=current(e.row);local owned,worn=self:RankOwned(row)
   local complete=e.manual==true or owned==true
   if complete then done=done+1 end
   if not d.pendingOnly or not complete then
    local source=self:RankSourceLabel(row) or '획득처 미등록';source=source:match('^[^\n]+') or source
    rows[#rows+1]={key=k,row=row,name=self:RankItemName(row,false),source=source,group=group(source),done=complete,manual=e.manual==true,owned=owned,worn=worn,stale=stale,slot=slotIndex[row.slot] or 999}
   end
  end
 end
 table.sort(rows,function(a,b)
  if a.done~=b.done then return not a.done end
  if d.sort=='source' and a.group~=b.group then return a.group<b.group end
  if a.slot~=b.slot then return a.slot<b.slot end
  if a.name~=b.name then return a.name<b.name end
  return a.key<b.key
 end)
 return rows,total,done
end
local window,scroll,child,heading,filter,sortBtn,opacityBtn,empty,resizeGrip,mainButton
local widgets={}
local resizing=false
local function text(parent,size,r,g,b)
 local f=parent:CreateFontString(nil,'OVERLAY','GameFontNormal')
 if f.SetFont then pcall(f.SetFont,f,'Fonts\\2002.TTF',size,'OUTLINE') end
 f:SetTextColor(r,g,b);f:SetJustifyH('LEFT');f:SetJustifyV('TOP');return f
end
local function bg(p,r,g,b,a)
 local t=p:CreateTexture(nil,'BACKGROUND');t:SetAllPoints();t:SetColorTexture(r,g,b,a);return t
end
local function button(p,label,w,h,fn)
 local b=CreateFrame('Button',nil,p);b:SetSize(w,h);local t=bg(b,.15,.21,.28,.92)
 b.label=text(b,11,.93,.95,.98);b.label:SetAllPoints();b.label:SetJustifyH('CENTER');b.label:SetJustifyV('MIDDLE');b.label:SetText(label)
 b:SetScript('OnClick',function(self)fn(self)end)
 b:SetScript('OnEnter',function()t:SetColorTexture(.25,.34,.43,.95)end)
 b:SetScript('OnLeave',function()t:SetColorTexture(.15,.21,.28,.92)end);return b
end
local function tip(owner,title,description)
 if not GameTooltip then return end
 GameTooltip:SetOwner(owner,'ANCHOR_RIGHT');GameTooltip:AddLine(title,1,.85,.45,true)
 if description then GameTooltip:AddLine(description,.87,.91,.96,true) end;GameTooltip:Show()
end
local function untip() if GameTooltip then GameTooltip:Hide() end end
function B:FarmSetMainButton(b) mainButton=b end
function B:FarmUpdateMainButton() if mainButton then mainButton.label:SetText('파밍 목록 ('..self:FarmCount()..')') end end
local function stringHeight(f,min,max)
 f:SetHeight(0);local h=f.GetStringHeight and f:GetStringHeight();return bounded(h,min,max,min)
end
local function makeRow()
 local r=CreateFrame('Button',nil,child);r:SetHeight(55);r.back=bg(r,.09,.13,.18,.65)
 r.icon=r:CreateTexture(nil,'ARTWORK');r.icon:SetSize(25,25);r.icon:SetPoint('TOPLEFT',r,'TOPLEFT',4,-5)
 r.title=text(r,12,.88,.93,1);r.title:SetPoint('TOPLEFT',r.icon,'TOPRIGHT',5,0);r.title:SetPoint('TOPRIGHT',r,'TOPRIGHT',-50,-5);r.title:SetHeight(16)
 if r.title.SetWordWrap then r.title:SetWordWrap(true) end
 r.source=text(r,11,.73,.83,.91);r.source:SetPoint('TOPLEFT',r.title,'BOTTOMLEFT',0,-2);r.source:SetPoint('TOPRIGHT',r,'TOPRIGHT',-5,-24);r.source:SetHeight(29)
 if r.source.SetWordWrap then r.source:SetWordWrap(true) end
 r.check=button(r,'□',20,19,function()if r.data then B:FarmMark(r.data.key) end end);r.check:SetPoint('TOPRIGHT',r,'TOPRIGHT',-25,-3)
 r.remove=button(r,'×',20,19,function()if r.data then B:FarmRemove(r.data.key) end end);r.remove:SetPoint('TOPRIGHT',r,'TOPRIGHT',-3,-3)
 r.check:SetScript('OnEnter',function()tip(r.check,'수동 획득 표시','가방·착용은 자동 확인. 수동 체크는 재접속 후에도 유지됩니다.')end);r.check:SetScript('OnLeave',untip)
 r.remove:SetScript('OnEnter',function()tip(r.remove,'목록에서 제거')end);r.remove:SetScript('OnLeave',untip)
 r:SetScript('OnClick',function(self)if not self.data then return end;if IsShiftKeyDown and IsShiftKeyDown() then B:RankChatLink(self.data.row) elseif B.ShowFarmItem then B:ShowFarmItem(self.data.row) end end)
 r:SetScript('OnEnter',function(self)if self.data then B:RankTooltip(self,self.data.row);if GameTooltip then GameTooltip:AddLine('클릭: 상세 획득처 · Shift+클릭: 채팅 링크',.85,.85,.85,true);GameTooltip:Show() end end end);r:SetScript('OnLeave',untip)
 return r
end
function B:RefreshFarmTracker()
 self:FarmUpdateMainButton()
 if not window or not window:IsShown() or not self.db then return end
 local d=self:FarmDB();local rows,total,done=self:FarmRows();heading:SetText('BiS 파밍  '..done..'/'..total)
 filter.label:SetText(d.pendingOnly and '미획득' or '전체');sortBtn.label:SetText(d.sort=='slot' and '부위순' or '획득처순');opacityBtn.label:SetText(math.floor(d.ui.alpha*100+.5)..'%')
 local width=math.max(180,scroll:GetWidth()-2);child:SetWidth(width)
 local old=scroll:GetVerticalScroll() or 0;local y=0
 for i,r in ipairs(widgets) do r:Hide();r.data=nil end
 for i,v in ipairs(rows) do
  local r=widgets[i];if not r then r=makeRow();widgets[i]=r end
  r.data=v;r:ClearAllPoints();r:SetPoint('TOPLEFT',child,'TOPLEFT',0,-y);r:SetWidth(width)
  local slot=self.slotNames and self.slotNames[v.row.slot] or v.row.slot
  r.title:SetText('['..slot..'] '..v.name);r.icon:SetTexture(self:RankIcon(v.row))
  local suffix=v.worn and ' · 착용' or v.owned and ' · 보유' or v.manual and ' · 완료' or ''
  if v.stale then suffix=suffix..' · 저장본' end
  if self:RankIsVariant(v.row) then suffix=suffix..' · 옵션 확인' end
  r.source:SetText(v.source..suffix);r.check.label:SetText(v.done and '✓' or '□')
  local th=stringHeight(r.title,16,32);r.title:SetHeight(th)
  r.source:ClearAllPoints();r.source:SetPoint('TOPLEFT',r,'TOPLEFT',34,-7-th);r.source:SetPoint('TOPRIGHT',r,'TOPRIGHT',-5,-7-th)
  local sh=stringHeight(r.source,16,42);r.source:SetHeight(sh);local rh=math.max(45,12+th+sh);r:SetHeight(rh);y=y+rh+2
  if v.done then r.title:SetTextColor(.48,.80,.59) else r.title:SetTextColor(.90,.94,1) end
  r:Show()
 end
 empty:SetText(total==0 and 'BiS 목록에서 장비를 체크하세요.' or (#rows==0 and '모든 목표 장비 획득 완료!' or ''));if #rows==0 then empty:Show() else empty:Hide() end
 local height=math.max(scroll:GetHeight(),y+2);child:SetHeight(height);scroll:SetVerticalScroll(math.max(0,math.min(old,height-scroll:GetHeight())))
end
local function saveGeometry()
 if not window then return end;local d=B:FarmDB();if not d then return end
 local x,y=window:GetCenter();local px,py=UIParent:GetCenter()
 if x and y and px and py then d.ui.x=x-px;d.ui.y=y-py end
 d.ui.width=window:GetWidth();d.ui.height=window:GetHeight()
end
local function createTracker()
 if window or not CreateFrame or not UIParent then return end
 local d=B:FarmDB();if not d then return end
 window=CreateFrame('Frame','ForeverBiSAuditFarmTracker',UIParent);B.farmFrame=window
 window:SetFrameStrata('MEDIUM');window:SetClampedToScreen(true);window:EnableMouse(true);window:SetMovable(true);window:SetResizable(true)
 local maxW=math.max(260,math.min(700,UIParent:GetWidth()-24));local maxH=math.max(150,math.min(720,UIParent:GetHeight()-24))
 if window.SetResizeBounds then window:SetResizeBounds(260,150,maxW,maxH) else if window.SetMinResize then window:SetMinResize(260,150) end;if window.SetMaxResize then window:SetMaxResize(maxW,maxH) end end
 window:SetSize(math.min(d.ui.width,maxW),math.min(d.ui.height,maxH));window:SetPoint('CENTER',UIParent,'CENTER',bounded(d.ui.x,-UIParent:GetWidth()/2,UIParent:GetWidth()/2,UIParent:GetWidth()/2-210),bounded(d.ui.y,-UIParent:GetHeight()/2,UIParent:GetHeight()/2,80))
 local back=bg(window,.04,.065,.09,d.ui.alpha);window:Hide()
 local bar=CreateFrame('Frame',nil,window);bar:SetPoint('TOPLEFT',window,'TOPLEFT',5,-4);bar:SetPoint('TOPRIGHT',window,'TOPRIGHT',-29,-4);bar:SetHeight(23);bar:EnableMouse(true);bar:RegisterForDrag('LeftButton')
 bar:SetScript('OnDragStart',function()window:StartMoving()end);bar:SetScript('OnDragStop',function()window:StopMovingOrSizing();saveGeometry()end)
 heading=text(bar,13,1,.82,.45);heading:SetAllPoints();heading:SetJustifyV('MIDDLE')
 local close=button(window,'×',22,21,function()window:Hide()end);close:SetPoint('TOPRIGHT',window,'TOPRIGHT',-4,-4)
 filter=button(window,'미획득',72,22,function()d.pendingOnly=not d.pendingOnly;B:RefreshFarmTracker()end);filter:SetPoint('TOPLEFT',window,'TOPLEFT',5,-31)
 sortBtn=button(window,'부위순',80,22,function()d.sort=d.sort=='slot' and 'source' or 'slot';B:RefreshFarmTracker()end);sortBtn:SetPoint('LEFT',filter,'RIGHT',4,0)
 opacityBtn=button(window,'82%',54,22,function()local n=d.ui.alpha;if n>=.99 then n=.45 elseif n<.55 then n=.65 elseif n<.75 then n=.82 else n=1 end;d.ui.alpha=n;back:SetColorTexture(.04,.065,.09,n);B:RefreshFarmTracker()end);opacityBtn:SetPoint('LEFT',sortBtn,'RIGHT',4,0)
 scroll=CreateFrame('ScrollFrame',nil,window,'UIPanelScrollFrameTemplate');scroll:SetPoint('TOPLEFT',window,'TOPLEFT',5,-59);scroll:SetPoint('BOTTOMRIGHT',window,'BOTTOMRIGHT',-28,19)
 child=CreateFrame('Frame',nil,scroll);child:SetSize(200,100);scroll:SetScrollChild(child)
 empty=text(child,12,.78,.84,.91);empty:SetPoint('TOPLEFT',child,'TOPLEFT',7,-10);empty:SetPoint('TOPRIGHT',child,'TOPRIGHT',-7,-10);empty:SetHeight(42)
 resizeGrip=CreateFrame('Button',nil,window);resizeGrip:SetSize(18,18);resizeGrip:SetPoint('BOTTOMRIGHT',window,'BOTTOMRIGHT',-2,2)
 local t=resizeGrip:CreateTexture(nil,'ARTWORK');t:SetAllPoints();t:SetTexture('Interface\\ChatFrame\\UI-ChatIM-SizeGrabber-Up')
 local function finishResize() if not resizing then return end;resizing=false;window:StopMovingOrSizing();saveGeometry();B:RefreshFarmTracker()end
 resizeGrip:SetScript('OnMouseDown',function(_,b)if b=='LeftButton' then resizing=true;window:StartSizing('BOTTOMRIGHT') end end)
 resizeGrip:SetScript('OnMouseUp',finishResize)
 resizeGrip:SetScript('OnUpdate',function()if resizing and IsMouseButtonDown and not IsMouseButtonDown('LeftButton') then finishResize() end end)
 window:SetScript('OnSizeChanged',function()if window:IsShown() then B:RefreshFarmTracker() end end)
 window:SetScript('OnShow',function()d.shown=true;B:RefreshFarmTracker()end);window:SetScript('OnHide',function()resizing=false;window:StopMovingOrSizing();saveGeometry();d.shown=window:IsShown() end)
end
function B:ToggleFarmTracker()
 if not self.db then self:Initialize() end;createTracker();if not window then return end
 if window:IsShown() then window:Hide() else window:Show() end
end
function B:OpenFarmTracker()
 if not self.db then self:Initialize() end;createTracker();if window then window:Show();self:RefreshFarmTracker() end
end
-- Keep tracker updates independent of the large BiS window.
if CreateFrame then
 local events=CreateFrame('Frame');local dirty,elapsed=false,0
 for _,e in ipairs({'PLAYER_LOGIN','PLAYER_ENTERING_WORLD','PLAYER_EQUIPMENT_CHANGED','BAG_UPDATE_DELAYED','BAG_UPDATE','GET_ITEM_INFO_RECEIVED','ITEM_DATA_LOAD_RESULT'}) do pcall(events.RegisterEvent,events,e) end
 events:SetScript('OnEvent',function(_,e)
  if e=='PLAYER_LOGIN' and not B.db and B.Initialize then B:Initialize() end
  if e=='PLAYER_LOGIN' or e=='PLAYER_ENTERING_WORLD' then local d=B:FarmDB();if d and d.shown and not window then B:OpenFarmTracker() end end
  if window and window:IsShown() then dirty=true end
 end)
 events:SetScript('OnUpdate',function(_,dt)if not dirty then return end;elapsed=elapsed+dt;if elapsed>=.25 then dirty=false;elapsed=0;B:RefreshFarmTracker() end end)
end
if SlashCmdList then
 local old=SlashCmdList.FOREVERBISAUDIT
 SlashCmdList.FOREVERBISAUDIT=function(msg) local s=(msg or ''):lower():gsub('^%s+',''):gsub('%s+$','');if s=='track' or s=='tracker' then B:ToggleFarmTracker() elseif old then old(msg) end end
 SLASH_FOREVERBISFARM1='/비스추적';SLASH_FOREVERBISFARM2='/fbistrack'
 SlashCmdList.FOREVERBISFARM=function()B:ToggleFarmTracker()end
end
