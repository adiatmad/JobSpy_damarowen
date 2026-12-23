import json, re, time, requests
S = requests.Session(); S.headers["User-Agent"] = "TemanCariKerja/1.0 (+https://github.com/adiatmad/JobSpy_damarowen)"
def t(label, url, **k):
    a = time.time()
    try: r = S.get(url, timeout=60, **k); print(label, r.status_code, len(r.text), round(time.time()-a, 1), "s", repr(r.text[:250]), flush=True); return r
    except Exception as e: print(label, type(e).__name__, round(time.time()-a, 1), "s", flush=True)
r = t("collinfo", "https://index.commoncrawl.org/collinfo.json")
api = r.json()[0]["cdx-api"]
t("pages", api, params={"url": "bamboohr.com", "matchType": "domain", "showNumPages": "true", "output": "json"})
t("p0", api, params={"url": "bamboohr.com", "matchType": "domain", "fl": "url", "page": 0})
t("p1", api, params={"url": "bamboohr.com", "matchType": "domain", "fl": "url", "page": 1})
t("wayback", "https://web.archive.org/cdx/search/cdx", params={"url": "bamboohr.com", "matchType": "domain", "fl": "original", "from": "20261001", "collapse": "urlkey:15", "limit": 500})
for n in ("c40", "civicus", "g2", "soundstripe", "doesnotexist-xyz1"):
    t(n, f"https://{n}.bamboohr.com/careers/list", allow_redirects=False)
t("info", "https://c40.bamboohr.com/careers/company-info")
a = time.time()
codes = [S.get("https://c40.bamboohr.com/careers/list", timeout=20).status_code for _ in range(20)]; print("20 calls", codes, round(time.time()-a, 1), "s")
