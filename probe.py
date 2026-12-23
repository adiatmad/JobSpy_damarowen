import collections, gzip, json, os, re, time
from concurrent.futures import ThreadPoolExecutor
import requests
S = requests.Session(); S.headers["User-Agent"] = "TemanCariKerja/1.0 (+https://github.com/adiatmad/JobSpy_damarowen)"
S.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=16, max_retries=requests.adapters.Retry(3, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))))
CC = "https://data.commoncrawl.org/cc-index/collections/{}/indexes/{}"
names = set(); t0 = time.time()
for c in S.get("https://index.commoncrawl.org/collinfo.json", timeout=60).json()[:6]:
    before, blocks, prev = len(names), [], None
    with S.get(CC.format(c["id"], "cluster.idx"), stream=True, timeout=120) as r:
        if r.status_code != 200: print(c["id"], r.status_code, flush=True); continue
        for line in r.iter_lines():
            if line.startswith(b"com,bamboohr"):
                if not blocks and prev: blocks.append(prev)
                blocks.append(line)
            elif blocks: break
            prev = line
    for b in blocks:
        _, f, off, ln, *_ = b.decode().split("\t")
        raw = S.get(CC.format(c["id"], f), headers={"Range": f"bytes={off}-{int(off)+int(ln)-1}"}, timeout=120).content
        names |= {m.decode() for m in re.findall(rb"^com,bamboohr,([a-z0-9-]+)\)", gzip.decompress(raw), re.M)}
    print(c["id"], "blocks", len(blocks), "new", len(names)-before, "total", len(names), round(time.time()-t0), "s", flush=True)
status = collections.Counter(); jobs = []; active = []
def board(n):
    try:
        r = S.get(f"https://{n}.bamboohr.com/careers/list", timeout=20, allow_redirects=False)
        if r.status_code != 200: return n, str(r.status_code), []
        return n, "ok", r.json()["result"]
    except Exception as e: return n, type(e).__name__, []
t1 = time.time()
with ThreadPoolExecutor(8) as ex:
    for i, (n, s, res) in enumerate(ex.map(board, sorted(names))):
        status[s] += 1
        if s == "ok": active.append(n)
        jobs += [{"board": n, **j} for j in res]
        if i % 1000 == 0: print(i, dict(status), len(jobs), round(time.time()-t1), "s", flush=True)
print("boards", len(names), dict(status), "jobs", len(jobs), round(time.time()-t1), "s", flush=True)
print("locationType", collections.Counter(str(j.get("locationType")) for j in jobs), "isRemote", collections.Counter(str(j.get("isRemote")) for j in jobs))
R = re.compile(r"indonesia|jakarta|\bbali\b|remote|worldwide|anywhere|south.?east asia", re.I)
want = [j for j in jobs if str(j.get("locationType")) == "1" or j.get("isRemote") or R.search(json.dumps(j))]
def detail(j):
    try: return {**j, "detail": S.get(f"https://{j['board']}.bamboohr.com/careers/{j['id']}/detail", timeout=20).json()["result"]["jobOpening"]}
    except Exception as e: return {**j, "error": type(e).__name__}
t2 = time.time()
with ThreadPoolExecutor(8) as ex: full = list(ex.map(detail, want))
print("details", len(full), "errors", sum("error" in f for f in full), round(time.time()-t2), "s", flush=True)
os.makedirs("out", exist_ok=True)
json.dump(full, open("out/probe.json", "w")); json.dump(jobs, open("out/all_jobs.json", "w")); open("out/companies.txt", "w").write("\n".join(active))
