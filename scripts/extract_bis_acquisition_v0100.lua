-- Export factual ID relationships, not third-party UI or text. Pinned NorgannonDB + corrected Questie facts.
local addon,norg,qguide,out,report=assert(arg[1]),assert(arg[2]),assert(arg[3]),assert(arg[4]),assert(arg[5])
local function chunk(path,env)
 local f,e=loadfile(path);assert(f,e)
 if env then if setfenv then setfenv(f,env) else f=assert(loadfile(path,'t',env)) end end
 return f
end
local function strchunk(s)
 local f=assert((loadstring or load)(s));if setfenv then setfenv(f,{}) end;return f()
end
local B,G={},{}
chunk(addon..'/RankedData.lua')('Bis',B)
chunk(qguide..'/KoreanGameData.lua')('Facts',G)
chunk(qguide..'/KoreanPlaces.lua')('Facts',G)
chunk(qguide..'/SourceFactsData.lua')('Facts',G)
local F=G.sourceFacts or {};local D={index={}};local env={NorgannonDB=D}
local packed={}
D._PackedLoader=function(_,kind)
 packed[kind]=packed[kind] or {};local dest=packed[kind]
 return function(id,name,data) dest[id]={name=name,packed=data} end
end
for _,kind in ipairs({'items','npcs','objects','quests','recipes','world'}) do chunk(norg..'/data/'..kind..'.lua',env)() end
local function get(kind,id)
 local row=packed[kind] and packed[kind][id];if not row then return nil end
 if not row.decoded then local r=row.packed and strchunk('return {'..row.packed..'}') or {};r.name=row.name;row.decoded=r end
 return row.decoded
end
local function norm(v) return type(v)=='string' and v:lower():gsub('[%s%p%c]','') or '' end
local function same(a,b) return norm(a)~='' and norm(a)==norm(b) end
local function sorted(t)
 local a={};for k in pairs(type(t)=='table' and t or {}) do a[#a+1]=k end
 table.sort(a,function(x,y)if type(x)==type(y) then return x<y else return type(x)<type(y) end end);return a
end
local function count(t)local n=0;for _ in pairs(t or {}) do n=n+1 end;return n end
local function nonempty(t)return type(t)=='table' and next(t)~=nil end
local function fact(kind,id) return F[kind] and F[kind][id] end
local function kname(kind,id,en)
 local f=fact(kind,id);if f and f.ko and same(f.name,en) then return f.ko end
 local n=G.enGameNames and G.enGameNames[kind] and G.enGameNames[kind][id]
 local k=G.koGameNames and G.koGameNames[kind] and G.koGameNames[kind][id]
 if k and same(n,en) then return k end
 return en or ('#'..id)
end
local function zonename(id)
 local z=D.zones and D.zones[id];local n=z and z.name
 return n and ((G.koTextReplacements or {})[n] or n) or ('지역 #'..tostring(id))
end
local function place(r)
 if not r then return nil end
 local z=tonumber(r.zone);if z and z>0 then return zonename(z) end
 for _,id in ipairs(sorted(r.spawns)) do if type(id)=='number' and id>0 then return zonename(id) end end
end
local function entity(kind,id)
 local plural=({npc='npcs',object='objects',quest='quests',item='items'})[kind]
 local n=get(plural,id);local f=fact(kind,id)
 if not n and not f then return '#'..id end
 local name=n and n.name or f.name
 local s=kname(kind,id,name)
 if kind=='npc' or kind=='object' then local z=place(n);if z then s=z..' / '..s end end
 return s..' (#'..id..')'
end
local function contacts(qid,q)
 local f=fact('quest',qid);local lines={}
 local a=q and q.starters or nil;local b=q and q.finishers or nil
 local function add(label,t,idx)
  local seen={};for _,spec in ipairs({{'npc','npcs',1},{'object','objects',2},{'item','items',3}}) do
   local lst=t and t[spec[2]] or nil
   if not nonempty(lst) and f and same(f.name,q and q.name or f.name) then lst=f[idx] and f[idx][spec[3]] end
   for i,id in ipairs(lst or {}) do if type(id)=='number' and i<=2 and not seen[id..spec[1]] then seen[id..spec[1]]=true;lines[#lines+1]=label..': '..entity(spec[1],id) end end
  end
 end
 add('시작',a,'startedBy');add('보고',b,'finishedBy')
 return lines
end
local professions={[164]='대장기술',[165]='가죽세공',[171]='연금술',[197]='재봉술',[202]='기계공학',[333]='마법부여',[185]='요리',[129]='응급치료',[755]='보석세공'}
local recipes={};for spell,r in pairs(D.recipes or {}) do if type(r.item)=='number' then recipes[r.item]=recipes[r.item] or {};recipes[r.item][#recipes[r.item]+1]=spell end end
for _,a in pairs(recipes) do table.sort(a) end
local wanted={};for _,r in ipairs(B.catalog) do wanted[r.itemId]=wanted[r.itemId] or {};wanted[r.itemId][#wanted[r.itemId]+1]=r end
local records={};local stats={ids=count(wanted),rows=#B.catalog,matched=0,paths=0,rowsWithPaths=0,missing=0,identityMismatch=0,existingPaths=0,coveredUnknownRows=0,koNames=0,variants=0,unresolved=0,oldBlankRows=0,oldBlankResolved=0}
local function matchrow(r,name)
 if same(r.name,name) then return true end
 -- A random-enchant candidate is explicitly tied to a base item ID. Verify its base name, not its suffix.
 if r.variant and type(name)=='string' and r.name:sub(1,#name+4):lower()==(name..' of '):lower() then return true end
 return false
end
local function writeLua(v)
 local typ=type(v);if typ=='string' then return string.format('%q',v) elseif typ=='number' or typ=='boolean' then return tostring(v) elseif typ=='table' then
  local p={'{'};for _,k in ipairs(sorted(v)) do p[#p+1]='['..writeLua(k)..']='..writeLua(v[k])..',' end;p[#p+1]='}';return table.concat(p)
 end;error(typ)
end
local function routeList(ids,kind,caption,max)
 local a={};for _,id in ipairs(ids) do if type(id)=='number' and id>0 then a[#a+1]=id end end
 local names={};for i,id in ipairs(a) do if i<=max then names[#names+1]=entity(kind,id) end end
 if #names==0 then return nil end
 return caption..': '..table.concat(names,' / ')..(#a>max and (' 외 '..(#a-max)..'곳 · 전체는 아이템 링크') or '')
end
local function idsUnion(...)
 local found={};for _,t in ipairs({...}) do for _,id in ipairs(t or {}) do if type(id)=='number' and id>0 then found[id]=true end end end;return sorted(found)
end
local function mapKeys(t)local a={};for k in pairs(type(t)=='table' and t or {}) do if type(k)=='number' and k>0 then a[#a+1]=k end end;table.sort(a);return a end
local function mapRank(t)
 local a=mapKeys(t);table.sort(a,function(x,y)local xx,yy=tonumber(t[x]) or 0,tonumber(t[y]) or 0;if xx==yy then return x<y end;return xx>yy end);return a
end
local function appendUnique(a,b)local seen={};for _,v in ipairs(a) do seen[v]=true end;for _,v in ipairs(b) do if not seen[v] then a[#a+1]=v;seen[v]=true end end end
local rep=assert(io.open(report,'w'));rep:write('itemId\tname\tidentity\tpathCount\toldBlankRows\tresolvedRows\tmethods\n')
for _,id in ipairs(sorted(wanted)) do
 local rows=wanted[id];local n=get('items',id);local f=fact('item',id);local name=n and n.name or f and f.name;local matches={};local blank=0
 for _,r in ipairs(rows) do if matchrow(r,name) then matches[#matches+1]=r end;if r.sourceKo=='획득처 확인 필요' or r.sourceKo=='획득처 세부 미확인' then blank=blank+1 end end
 stats.oldBlankRows=stats.oldBlankRows+blank
 if #matches>0 then
  stats.matched=stats.matched+1;local f=f and same(f.name,name) and f or nil;local r={en=name,ko=kname('item',id,name),paths={},kinds={},refs={}}
  if r.ko==name then r.ko=nil else stats.koNames=stats.koNames+1 end
  local function add(kind,line) if line and line~='' then r.paths[#r.paths+1]=line;if not r.kinds[kind] then r.kinds[kind]=true end end end
  if n then r.refs.norgannon=true end;if f then r.refs.questie=true end
  local d=n and n.drops or {};local direct=mapRank(d.npcs);appendUnique(direct,f and f.npcDrops or {});local objects=mapRank(d.objects);appendUnique(objects,f and f.objectDrops or {});local containers=mapRank(d.items);appendUnique(containers,f and f.itemDrops or {});local vendors=mapKeys(n and n.vendors);appendUnique(vendors,f and f.vendors or {});local quests=idsUnion(n and n.rewardOf or {},f and f.questRewards or {})
  -- Quest reward relationship is not the item merely being a quest objective.
  for _,qid in ipairs(quests) do local q=get('quests',qid);local qf=fact('quest',qid)
   if (q and not q.hidden or not q and qf and not qf.excluded) then
    add('quest','퀘스트 보상: '..entity('quest',qid));for _,s in ipairs(contacts(qid,q)) do r.paths[#r.paths+1]=s end
   end
  end
  for _,spell in ipairs(recipes[id] or {}) do local rec=D.recipes[spell];add('craft','제작: '..(professions[rec.skill] or ('전문기술 #'..tostring(rec.skill)))..(rec.learn and (' 숙련 '..rec.learn) or '')..' · 제작법 #'..spell)
   local mats={};for _,m in ipairs(rec.reagents or {}) do if type(m[1])=='number' and type(m[2])=='number' then mats[#mats+1]=entity('item',m[1])..' ×'..m[2] end end;if #mats>0 then r.paths[#r.paths+1]='재료: '..table.concat(mats,' / ') end
   if nonempty(rec.items) then for _,iid in ipairs(rec.items) do local ri=get('items',iid);r.paths[#r.paths+1]='도안: '..entity('item',iid);if ri then local dv=routeList(mapKeys(ri.vendors),'npc','도안 상인',3);if dv then r.paths[#r.paths+1]=dv end;local dd=routeList(mapRank(ri.drops and ri.drops.npcs),'npc','도안 드롭',3);if dd then r.paths[#r.paths+1]=dd end;local dq=routeList(ri.rewardOf or {},'quest','도안 퀘스트',3);if dq then r.paths[#r.paths+1]=dq end end end end
   local trainers=routeList(mapKeys(rec.trainers),'npc','제작법 기술 전문가',3);if trainers then r.paths[#r.paths+1]=trainers end
   local qs=routeList(rec.quests or {},'quest','제작법 퀘스트',3);if qs then r.paths[#r.paths+1]=qs end
  end
  add('vendor',routeList(vendors,'npc','판매·교환 NPC',5))
  add('drop',routeList(direct,'npc','드롭',5))
  add('object',routeList(objects,'object','상자·오브젝트',4))
  add('container',routeList(containers,'item','개봉 아이템',4))
  local lootN,lootO={},{};for _,lid in ipairs(mapKeys(d.lootTables)) do local lt=D.lootTables and D.lootTables[lid];if lt then appendUnique(lootN,lt.npcs or {});appendUnique(lootO,lt.objects or {}) end end
  if #lootN>0 then table.sort(lootN);add('world',routeList(lootN,'npc','공용 전리품 후보',5)) end
  if #lootO>0 then table.sort(lootO);add('object',routeList(lootO,'object','공용 상자 후보',4)) end
  if n then if n.pvpRank then r.pvpRank=n.pvpRank end;if n.repStanding and n.repFaction then r.repStanding=n.repStanding;r.repFaction=n.repFaction end;if n.side then r.side=n.side end end
  -- Independently reviewed Wowhead Forever item pages, by exact ID/name, no inferred price.
  if id==272411 and same(name,'Arcanoweave Cloak') then r.refs.wowhead=true;r.paths[#r.paths+1]='와우헤드 포에버: 가시덤불 골짜기 / 픽스 시직스 판매';r.kinds.vendor=true;if #vendors==0 then r.label='판매·교환 NPC: 가시덤불 골짜기 / 픽스 시직스' end end
  if id==12709 and same(name,"Pip's Skinner") then r.refs.wowhead=true;r.paths[#r.paths+1]='와우헤드 포에버: 검은바위 첨탑 / 괴수 드롭';r.kinds.drop=true end
  if count(r.kinds)>0 then stats.paths=stats.paths+1;stats.rowsWithPaths=stats.rowsWithPaths+#matches;for _,row in ipairs(matches) do if row.status=='unknown' then stats.coveredUnknownRows=stats.coveredUnknownRows+1 end;if row.sourceKo=='획득처 확인 필요' or row.sourceKo=='획득처 세부 미확인' then stats.oldBlankResolved=stats.oldBlankResolved+1 end end end
  if count(r.kinds)==0 then stats.unresolved=stats.unresolved+1 end
  records[id]=r;rep:write(table.concat({id,name,'matched',count(r.kinds),blank,count(r.kinds)>0 and #matches or 0,table.concat(sorted(r.kinds),'+')},'\t')..'\n')
 else
  if name then stats.identityMismatch=stats.identityMismatch+1 else stats.missing=stats.missing+1 end
  rep:write(table.concat({id,rows[1].name,name and 'mismatch' or 'absent',0,blank,0,''},'\t')..'\n')
 end
end
rep:close()
local w=assert(io.open(out,'w'));w:write('-- Factual acquisition relationships; source/version attribution in Docs.\nlocal _,B=...\nB.acquisitionFacts={}\n')
for _,id in ipairs(sorted(records)) do w:write('B.acquisitionFacts['..id..']='..writeLua(records[id])..'\n') end
w:write('B.acquisitionStats='..writeLua(stats)..'\n');w:close()
for _,key in ipairs(sorted(stats)) do print('ACQUISITION',key,stats[key]) end
assert(stats.ids==1149 and stats.rows==4408 and stats.matched>900 and stats.paths>800,'source coverage unexpectedly low')
