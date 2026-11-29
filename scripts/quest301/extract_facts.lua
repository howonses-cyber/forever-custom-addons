-- Run with the pinned QuestieDB source as cwd, using its offline corrected-data loader.
-- Export only factual fields, names, IDs, source relations and coordinate candidates.
-- No third-party addon, logic, story text or assets are copied to the package.
local addonRoot,eqRoot,norgRoot,outPath,reportPath=assert(arg[1]),assert(arg[2]),assert(arg[3]),assert(arg[4]),assert(arg[5])
local config=dofile('src/config.lua')
local flavor=assert(config.flavorByName.Forever)
local loaded,stats=dofile('generator/flavor.lua').load(flavor,nil,true)
-- The offline raw loader installs a minimal mock LibStub that does not implement
-- real library registration. Clear it before importing the standalone client emulator.
local savedLibStub=rawget(_G,'LibStub')
_G.LibStub=nil
local mapLookup=dofile('validators/zones.lua').BuildAreaLookup(flavor)
_G.LibStub=savedLibStub
local old={};assert(loadfile(addonRoot..'/KoreanGameData.lua'))('Facts',old)
local locales={};local input=dofile('generator/l10n-inputs.lua')
for _,kind in ipairs({'Quest','Npc','Object','Item'}) do
 local rows,corrections=input.load('l10n',flavor,kind,'koKR')
 for _,correction in ipairs(corrections) do for id,fields in pairs(correction) do
  if fields==false then rows[id]=nil else
   rows[id]=rows[id] or {};for k,v in pairs(fields) do rows[id][k]=v~=false and v or nil end
  end
 end end
 locales[kind]=rows
end
local function nonempty(v) if type(v)=='table' then return next(v)~=nil end return v~=nil and v~=false and v~=0 and v~='' end
local function norm(s) return type(s)=='string' and s:lower():gsub('[%s%p%c]','') or nil end
local function same(a,b) return type(a)=='string' and type(b)=='string' and norm(a)==norm(b) end
local function pos(v) return type(v)=='number' and v>0 and v%1==0 end
local function keys(t) local ks={} for k in pairs(type(t)=='table' and t or {}) do ks[#ks+1]=k end table.sort(ks,function(a,b)if type(a)==type(b) then return a<b end return type(a)<type(b) end);return ks end
local function count(t)local n=0;for _ in pairs(t or {}) do n=n+1 end;return n end
local function raw(kind,id,key) local entry=loaded[kind];local r=entry.entities[id];return r and r[entry.meta.keys[key]] end
local function numericList(list)
 local result,seen={},{};for _,v in ipairs(type(list)=='table' and list or {}) do
  local n=type(v)=='table' and v[1] or v
  if pos(n) and not seen[n] then seen[n]=true;result[#result+1]=n end
 end
 return #result>0 and result or nil
end
local function grouped(a,b,c)
 local out={[1]=numericList(a),[2]=numericList(b),[3]=numericList(c)}
 return nonempty(out) and out or nil
end
local function objectiveRows(groups,structured)
 local out={}
 if type(groups)~='table' then return nil end
 for i=1,3 do
  local g=structured and groups[({'npcs','objects','items'})[i]] or groups[i]
  local list={};for _,v in ipairs(type(g)=='table' and g or {}) do
   local n=type(v)=='table' and (structured and v.id or v[1]) or v
   if pos(n) then list[#list+1]={n} end
  end
  if #list>0 then out[i]=list end
 end
 return nonempty(out) and out or nil
end
local function readPacked(path)
 local rows={}
 local chunk=assert(loadfile(path));setfenv(chunk,{NorgannonDB={_PackedLoader=function(self,kind)
  return function(id,name,packed)
   local data={};if packed then local f=assert(loadstring('return {'..packed..'}'));setfenv(f,{});data=f() end
   data.name=name;rows[id]=data
  end
 end}});chunk();return rows
end
local nq=readPacked(norgRoot..'/data/quests.lua')
local ni=readPacked(norgRoot..'/data/items.lua')
local nn=readPacked(norgRoot..'/data/npcs.lua')
local no={};local f=io.open(norgRoot..'/data/objects.lua','r');if f then f:close();no=readPacked(norgRoot..'/data/objects.lua') end
local eq={};for _,path in ipairs({'QuestAvailable','QuestTurnIn','QuestSources'}) do
 local f=assert(loadfile(eqRoot..'/Data/'..path..'_Forever.lua'));setfenv(f,{});f('Facts',eq)
end
local ea=assert(eq.CLASSIC_QUEST_AVAILABLE);local et=assert(eq.CLASSIC_QUEST_TURNIN)
local out={quest={},item={},npc={},object={},maps={},sources={questie='46d104c6a783afb088b25ff2fd335e04af51a266',everything='0917ef65f1c5519072ba3b394449a89c70f46ea8',norgannon='d3d144a8b2d32ae7fb6a0390141f35b3aa55d216'}}
local needed={npc={},object={},item={}}
local function mark(kind,id) if pos(id) then needed[kind][id]=true end end
local function contacts(row)
 if type(row)~='table' then return end
 for i,k in ipairs({'npc','object','item'}) do for _,v in ipairs(row[i] or {}) do mark(k,v) end end
end
local function markObjectives(row)
 if type(row)~='table' then return end
 for i,k in ipairs({'npc','object','item'}) do for _,v in ipairs(row[i] or {}) do mark(k,v[1]) end end
end
local function mapPoints(qid,stage,row)
 if not same(ea.names and ea.names[qid],row.name) then return nil end
 local data=stage=='pickup' and ea.start[qid] or stage=='report' and et[qid]
 local c=stage=='pickup' and row.startedBy or row.finishedBy
 if type(c)~='table' or (stage=='pickup' and nonempty(c[3])) then return nil end
 local points={};local unique={}
 for _,map in ipairs(keys(data)) do for _,v in ipairs(data[map]) do
  local eid=math.floor(v/1e9);local kind=math.floor(v/1e8)%10;local rest=v%1e8
  local x=math.floor(rest/1e4)/1e4;local y=(rest%1e4)/1e4
  local allowed=false;for _,v in ipairs(c[kind] or {}) do if v==eid then allowed=true end end
  if allowed and (kind==1 or kind==2) and map>0 and map~=1414 and map~=1415 and map~=947 and x>=0 and x<=1 and y>=0 and y<=1 then
   local key=map..':'..kind..':'..eid
   if not unique[key] then unique[key]=true;points[#points+1]={map,x,y,kind,eid} end
  end
 end end
 return #points>0 and points or nil
end
local function englishTextMatches(id,text,name)
 local en=old.enQuestObjectives and old.enQuestObjectives[id]
 local original=old.enGameNames and old.enGameNames.quest[id]
 if not same(name,original) or type(text)~='table' or type(en)~='table' or #text==0 or #text~=#en then return false end
 for i,v in ipairs(text) do if v~=en[i] then return false end end
 return true
end
local report={counts={},missing={},source='Corrected Forever data; known names only; NYI/UNUSED/hidden separated; runtime availability not asserted'}
local c=report.counts
local function bump(k,n)c[k]=(c[k] or 0)+(n or 1) end
local function addMissing(id,field)report.missing[#report.missing+1]={id,field};bump('missing_'..field)end
local sourceItems={}
local function choose(base,extra,field) if nonempty(base) then return base end;if nonempty(extra) then bump('filled_'..field);return extra end end
for _,id in ipairs(keys(loaded.Quest.entities)) do
 local name=raw('Quest',id,'name')
 if type(name)=='string' and name~='' and pos(id) then
  bump('quests_total')
  local n=nq[id];if not (n and same(n.name,name)) then n=nil end
  local q={name=name,ko=locales.Quest[id] and locales.Quest[id].name}
  local skipped=name:lower():find('<nyi>',1,true) or name:lower():find('<unused>',1,true) or (n and n.hidden)
  q.excluded=skipped and true or nil
  if skipped then bump('hidden_or_unconfirmed') else bump('audited_quests') end
  local function qraw(k)return raw('Quest',id,k)end
  local a=qraw('startedBy');local b=qraw('finishedBy')
  local alt=n and n.starters or {};local fin=n and n.finishers or {}
  q.startedBy=choose(type(a)=='table' and grouped(a[1],a[2],a[3]),grouped(alt.npcs,alt.objects,alt.items),'starter')
  q.finishedBy=choose(type(b)=='table' and grouped(b[1],b[2]),grouped(fin.npcs,fin.objects),'finisher')
  q.requiredLevel=choose(qraw('requiredLevel'),n and n.minLevel,'level')
  q.questLevel=choose(qraw('questLevel'),n and n.level,'quest_level')
  q.sourceItemId=choose(qraw('sourceItemId'),n and n.sourceItem,'provided')
  q.requiredSourceItems=numericList(qraw('requiredSourceItems'))
  q.objectives=choose(objectiveRows(qraw('objectives')),objectiveRows(n and n.objectives,true),'objectives')
  local ot=qraw('objectivesText');q.textMatch=englishTextMatches(id,ot,name) or (not nonempty(ot) and n and n.text and englishTextMatches(id,n.text.objectives,name)) or nil
  -- The old Korean text is only reused if the exact English source still agrees.
  q.pickup=mapPoints(id,'pickup',q);q.report=mapPoints(id,'report',q)
  if q.pickup then bump('pickup_reference') end;if q.report then bump('report_reference') end
  if n and not skipped and n.rewards then
   local items=numericList(n.rewards.items);local xp=n.rewards.xpConfirmed==true and pos(n.rewards.xp) and n.rewards.xp or nil
   if items or xp then q.reward={items=items,xp=xp};bump('reward_reference');for _,iid in ipairs(items or {}) do mark('item',iid) end end
  end
  contacts(q.startedBy);contacts(q.finishedBy);markObjectives(q.objectives)
  mark('item',q.sourceItemId);for _,iid in ipairs(q.requiredSourceItems or {}) do mark('item',iid) end
  if not skipped then
   if not q.startedBy then addMissing(id,'starter') end;if not q.finishedBy then addMissing(id,'finisher') end
   if not pos(q.requiredLevel) then addMissing(id,'level') end
   if not nonempty(ot) and not q.textMatch and not q.objectives then addMissing(id,'goal') end
   if not q.reward then addMissing(id,'reward') end
  end
  out.quest[id]=q
 end
end
local function positiveMap(t)
 local a={};for _,id in ipairs(keys(type(t)=='table' and t or {})) do if pos(id) and (type(t[id])~='number' or t[id]>0) then a[#a+1]=id end end
 return #a>0 and a or nil
end
local function entityName(kind,id,n)
 local name=raw(kind,id,'name');if type(name)=='string' and name~='' then return name,n and same(n.name,name) and n or nil end
 return n and n.name,n
end
-- Traverse the item relation closure (nested containers, rewards, vendors), bounded by
-- the actual finite source ID set. No recursive navigation or recipe guess is generated.
local processed={};local changed=true
while changed do
 changed=false
 for _,iid in ipairs(keys(needed.item)) do if not processed[iid] then
  processed[iid]=true;changed=true
  local name,n=entityName('Item',iid,ni[iid]);if name then
   local row={name=name,ko=locales.Item[iid] and locales.Item[iid].name}
   local function r(k)return raw('Item',iid,k)end
   row.npcDrops=choose(numericList(r('npcDrops')),n and positiveMap(n.drops and n.drops.npcs),'npc_drops')
   row.objectDrops=choose(numericList(r('objectDrops')),n and positiveMap(n.drops and n.drops.objects),'object_drops')
   row.itemDrops=choose(numericList(r('itemDrops')),n and positiveMap(n.drops and n.drops.items),'container')
   row.vendors=choose(numericList(r('vendors')),n and numericList(keys(n.vendors or {})),'vendor')
   row.questRewards=choose(numericList(r('questRewards')),n and numericList(n.rewardOf),'quest_reward_item')
   for _,v in ipairs(row.npcDrops or {}) do mark('npc',v) end
   for _,v in ipairs(row.objectDrops or {}) do mark('object',v) end
   for _,v in ipairs(row.vendors or {}) do mark('npc',v) end
   for _,v in ipairs(row.itemDrops or {}) do mark('item',v) end
   out.item[iid]=row
  end
 end end
end
for _,spec in ipairs({{'Npc','npc',nn},{'Object','object',no}}) do
 local kind,k,source=spec[1],spec[2],spec[3]
 for _,id in ipairs(keys(needed[k])) do
  local name,n=entityName(kind,id,source[id]);if name then
   local row={name=name,ko=locales[kind][id] and locales[kind][id].name}
   local sp=raw(kind,id,'spawns');local spawns={}
   for _,area in ipairs(keys(type(sp)=='table' and sp or {})) do
    if pos(area) and type(sp[area])=='table' then
     local list={};for _,p in ipairs(sp[area]) do
      if type(p)=='table' and type(p[1])=='number' and type(p[2])=='number' and ((p[1]>=0 and p[1]<=100 and p[2]>=0 and p[2]<=100) or (p[1]==-1 and p[2]==-1)) then list[#list+1]={p[1],p[2]};if #list>=12 then break end end
     end
     spawns[area]=list;local m=mapLookup(area);if pos(m) then out.maps[area]=m end
    end
   end
   -- An older source's zone can describe a location, but its coordinate frame
   -- may predate Forever. Do not use its numeric spawns to create a map pin.
   if not nonempty(spawns) and n and pos(n.zone) then spawns[n.zone]={};bump('landmark_area');local m=mapLookup(n.zone);if pos(m) then out.maps[n.zone]=m end end
   row.spawns=nonempty(spawns) and spawns or nil;out[k][id]=row
  end
 end
end
local function anyContact(row)
 for i,k in ipairs({'npc','object','item'}) do for _,id in ipairs(row and row[i] or {}) do if out[k][id] then return true end end end
end
local function anyLocation(row,points)
 if points then return true end
 for i,k in ipairs({'npc','object'}) do for _,id in ipairs(row and row[i] or {}) do local v=out[k][id];if v and nonempty(v.spawns) then return true end end end
end
local function itemSource(iid,q,starting)
 local t=out.item[iid];return (not starting and iid==q.sourceItemId) or t and (nonempty(t.npcDrops) or nonempty(t.objectDrops) or nonempty(t.itemDrops) or nonempty(t.vendors) or nonempty(t.questRewards))
end
for _,id in ipairs(keys(out.quest)) do local q=out.quest[id];if not q.excluded then
 if q.startedBy and not anyContact(q.startedBy) then addMissing(id,'starter_name') end
 if q.finishedBy and not anyContact(q.finishedBy) then addMissing(id,'finisher_name') end
 if q.startedBy then
  if nonempty(q.startedBy[3]) then
   local ok=false;for _,iid in ipairs(q.startedBy[3]) do if itemSource(iid,q,true) then ok=true end end
   if not ok then addMissing(id,'start_item_source') end
  elseif not anyLocation(q.startedBy,q.pickup) then addMissing(id,'pickup_location') end
 end
 if q.finishedBy and not anyLocation(q.finishedBy,q.report) then addMissing(id,'report_location') end
 local missing=false;for _,it in ipairs(q.objectives and q.objectives[3] or {}) do if not itemSource(it[1],q) then missing=true end end
 if missing then addMissing(id,'objective_item_source') end
end end
c.items=count(out.item);c.npcs=count(out.npc);c.objects=count(out.object);c.maps=count(out.maps);c.missing_fields=#report.missing
local missingQuest={};for _,r in ipairs(report.missing) do missingQuest[r[1]]=true end;c.quests_with_missing=count(missingQuest)
local function serialize(t)
 local tp=type(t)
 if tp=='string' then return string.format('%q',t) elseif tp=='boolean' then return tostring(t) elseif tp=='number' then assert(t==t and t~=math.huge and t~=-math.huge);return string.format('%.15g',t) end
 assert(tp=='table',tp);local a={};for _,k in ipairs(keys(t)) do a[#a+1]='['..serialize(k)..']='..serialize(t[k]) end;return '{'..table.concat(a,',')..'}'
end
local f=assert(io.open(outPath,'wb'));f:write('-- Factual references from pinned Forever datasets; see Docs/SourceCoverage_v301.md.\nlocal addon,G=...\nG.sourceFacts={}\n')
for _,k in ipairs({'quest','npc','object','item','maps','sources'}) do
 f:write('G.sourceFacts.',k,'={}\n');local n=0
 for _,id in ipairs(keys(out[k])) do
  if n%80==0 then f:write('do local function fill(t)\n') end
  f:write('t[',serialize(id),']=',serialize(out[k][id]),'\n');n=n+1
  if n%80==0 then f:write('end fill(G.sourceFacts.',k,') end\n') end
 end
 if n%80~=0 then f:write('end fill(G.sourceFacts.',k,') end\n') end
end
f:close()
local r=assert(io.open(reportPath,'wb'));r:write('Metric,Count\n');for _,k in ipairs(keys(c)) do r:write(k,',',c[k],'\n');print('COVERAGE '..k..'='..c[k]) end;r:write('\nQuest ID,Missing reference field\n');for _,v in ipairs(report.missing) do r:write(v[1],',',v[2],'\n') end;r:close()
assert(c.quests_total>4000 and c.items>1000 and (c.reward_reference or 0)>2000 and (c.pickup_reference or 0)>2000,'source schema/coverage mismatch')
assert(out.quest[92065] and out.quest[96393] and out.quest[7761],'missing expected Forever quests')
