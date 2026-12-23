"""Temporary: measure what BambooHR publishes before designing the filter."""
import collections, json, re, time
from concurrent.futures import ThreadPoolExecutor
import requests
S = requests.Session()
S.headers["User-Agent"] = "TemanCariKerja/1.0 (+https://github.com/adiatmad/JobSpy_damarowen)"
S.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=16))
names = set(); t0 = time.time()
crawls = S.get("https://index.commoncrawl.org/collinfo.json", timeout=60).json()
def cdx(api, **p):
    for k in range(6):
        try:
            r = S.get(api, params={"url": "bamboohr.com", "matchType": "domain", **p}, timeout=180)
            if r.status_code == 200: return r.text
            print("cdx", r.status_code, r.text[:100].strip(), flush=True)
        except requests.RequestException as e: print("cdx", type(e).__name__, flush=True)
        time.sleep(5 * (k + 1))
    return ""
for c in crawls[:4]:
    info = cdx(c["cdx-api"], showNumPages="true", output="json")
    print(c["id"], info.strip()[:200], flush=True)
    try: pages = json.loads(info)["pages"]
    except Exception: pages = 1
    before = len(names)
    for p in range(pages):
        names |= set(m.lower() for m in re.findall(r"https?://([a-z0-9-]+)\.bamboohr\.com", cdx(c["cdx-api"], fl="url", page=p), re.I))
        time.sleep(1)
    print(c["id"], "pages", pages, "new", len(names) - before, "total", len(names), round(time.time() - t0), "s", flush=True)
status = collections.Counter(); jobs = []
def board(n):
    try:
        r = S.get(f"https://{n}.bamboohr.com/careers/list", timeout=20, allow_redirects=False)
        if r.status_code != 200: return n, str(r.status_code), []
        return n, "ok", r.json()["result"]
    except Exception as e: return n, type(e).__name__, []
t1 = time.time(); active = []
with ThreadPoolExecutor(8) as ex:
    for n, s, res in ex.map(board, sorted(names)):
        status[s] += 1
        if s == "ok": active.append(n)
        jobs += [{"board": n, **j} for j in res]
print("boards", len(names), dict(status), "jobs", len(jobs), round(time.time() - t1), "s", flush=True)
print("locationType", collections.Counter(str(j.get("locationType")) for j in jobs), "isRemote", collections.Counter(str(j.get("isRemote")) for j in jobs))
remote = [j for j in jobs if str(j.get("locationType")) == "1" or j.get("isRemote")]
extra = [j for j in jobs if j not in remote and re.search(r"indonesia|jakarta|\bbali\b|remote|worldwide|anywhere", json.dumps(j), re.I)]
def detail(j):
    try: return {**j, "detail": S.get(f"https://{j['board']}.bamboohr.com/careers/{j['id']}/detail", timeout=20).json()["result"]["jobOpening"]}
    except Exception as e: return {**j, "error": type(e).__name__}
t2 = time.time()
with ThreadPoolExecutor(8) as ex: full = list(ex.map(detail, remote + extra))
print("remote", len(remote), "extra", len(extra), "errors", sum("error" in f for f in full), round(time.time() - t2), "s", flush=True)
for n in active[:3]:
    r = S.get(f"https://{n}.bamboohr.com/careers/company-info", timeout=20); print(n, r.status_code, r.text[:400])
import os; os.makedirs("out", exist_ok=True)
json.dump(full, open("out/probe.json", "w")); json.dump(jobs, open("out/all_jobs.json", "w")); open("out/companies.txt", "w").write("\n".join(active))
