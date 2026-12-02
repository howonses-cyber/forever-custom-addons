#!/usr/bin/env python3
"""Diagnose public WOWF source reachability, never treat an error as valid HTML."""
import concurrent.futures,json,subprocess,pathlib,re
from urllib.parse import urlsplit
OUT=pathlib.Path("wowf-probe")
OUT.mkdir(exist_ok=True)
TARGETS={
 "root":"https://wowf.io/",
 "about":"https://wowf.io/en/about",
 "robots":"https://wowf.io/robots.txt",
 "shaman-en":"https://wowf.io/en/bis/shaman/enhancement",
 "shaman-ko":"https://wowf.io/ko/bis/shaman/enhancement",
 "shaman-trailing":"https://wowf.io/en/bis/shaman/enhancement/",
 "control":"https://foreverwow.gg/shaman/enhancement/pre-raid/",
}
def probe(x):
 name,url=x
 body=OUT/(name+".body");hdr=OUT/(name+".headers")
 p=subprocess.run(["curl","--location","--max-redirs","4","--max-time","18","--silent","--show-error","--dump-header",str(hdr),"--output",str(body),"--write-out","%{http_code} %{size_download} %{url_effective} %{time_total}","--user-agent","ForeverBiSAudit public source diagnostics/1.0",url],capture_output=True,text=True)
 parts=p.stdout.strip().split()
 code=int(parts[0]) if parts and parts[0].isdigit() else 0
 raw=body.read_bytes() if body.exists() else b""
 headers=hdr.read_text(errors="replace") if hdr.exists() else ""
 allowed=[l for l in headers.splitlines() if re.match(r"(?i)^(HTTP/|server:|via:|date:|location:|content-type:|content-length:|retry-after:|cf-ray:|x-cache:)",l)]
 effective=parts[2] if len(parts)>2 else ""
 title=re.search(r"<title[^>]*>(.*?)</title>",raw.decode("utf-8","replace"),re.I|re.S)
 ok=p.returncode==0 and code==200 and len(raw)>200 and urlsplit(effective).hostname=="wowf.io" and bool(title and "BiS" in title.group(1) and "WOWF" in title.group(1))
 return {"name":name,"url":url,"status":code,"bytes":len(raw),"effective":effective,"curl_exit":p.returncode,"headers":allowed,"title":title.group(1)[:200] if title else None,"ranking_response":ok,"error":p.stderr[:200]}
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
 results=list(ex.map(probe,TARGETS.items()))
(OUT/"report.json").write_text(json.dumps(results,indent=2)+"\n")
for r in results:print(json.dumps(r,ensure_ascii=False),flush=True)
if not any(r["ranking_response"] for r in results):
 raise SystemExit("WOWF ranking response unavailable: preserve previous source data; no publication")
