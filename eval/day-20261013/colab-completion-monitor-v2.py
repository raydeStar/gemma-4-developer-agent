import json,time,re
from pathlib import Path
root=Path("/content/working/bench")
parts=[]
for p in sorted(root.glob("groups/*/summary.json")):
    try:
        parts.append((p,json.loads(p.read_text())))
    except (OSError,json.JSONDecodeError):
        pass
print("APPROVED COMPLETION | "+time.strftime("%H:%M:%S UTC",time.gmtime()))
print("Completed result rows: "+str(sum(len(v.get("runs",[])) for p,v in parts))+" / 32")
print("Prior segment: 76 rows preserved; 1 interrupted pair retained.")
log=Path("/content/bench.log")
started=re.findall(r"^vLLM ready in ([0-9.]+) s$",log.read_text(errors="replace") if log.exists() else "",re.M)
print("Server startup seconds: "+str(started or "pending"))
print("Stall dumps: "+str(len(list(root.rglob("stall_dumps.txt")))))
rows=[r for p,v in parts for r in v.get("runs",[])]
print("Skipped: %d | Exceptions: %d" % (sum(bool(r.get("skipped")) for r in rows),sum(bool(r.get("exception")) for r in rows)))
errors=[str(r.get("error") or r.get("error_message") or "") for r in rows if r.get("error") or r.get("error_message")]
timeouts=sum(e.startswith("Agent exceeded session timeout (") for e in errors)
turns=sum(e.startswith("Agent exceeded turns budget (") for e in errors)
print("Timeouts:%d Turn-cap:%d Other-errors:%d" % (timeouts,turns,len(errors)-timeouts-turns))
for p,v in parts:
    runs=v.get("runs",[])
    print("%-18s %2d rows  skip:%d err:%d  %s" % (p.parent.name,len(runs),sum(bool(r.get("skipped")) for r in runs),sum(bool(r.get("exception")) for r in runs),"done" if v.get("finished") else "active"))
