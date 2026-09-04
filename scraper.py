#!/usr/bin/env python3
"""
TC Prospects Scraper v3.0
Fuentes: DuckDuckGo · Sitios web · Instagram bio · Email guessing + verificación SMTP

Uso:
  python scraper.py                      # Todas las marcas
  python scraper.py --id 5              # Solo marca ID 5
  python scraper.py --name "Bridgestone"# Por nombre
  python scraper.py --missing           # Solo las que no tienen email
  python scraper.py --test              # Modo test (no guarda)
  python scraper.py --no-smtp           # Sin verificación SMTP (más rápido)
"""

import requests
from bs4 import BeautifulSoup
import json, re, time, random, argparse, sys, os
import smtplib, unicodedata
from urllib.parse import quote_plus, urlparse
from datetime import datetime

# ── DuckDuckGo ─────────────────────────────────────────
try:
    from ddgs import DDGS
    HAS_DDG = True
except ImportError:
    try:
        from duckduckgo_search import DDGS  # nombre viejo, por compatibilidad
        HAS_DDG = True
    except ImportError:
        HAS_DDG = False
        print("[!] Instalá el paquete de búsqueda: pip install ddgs")

# ── DNS (para verificación SMTP) ────────────────────────
try:
    import dns.resolver
    HAS_DNS = True
except ImportError:
    HAS_DNS = False

# ── ANSI ────────────────────────────────────────────────
R="\033[91m"; G="\033[92m"; Y="\033[93m"; B="\033[94m"
M="\033[95m"; C="\033[96m"; W="\033[97m"; DIM="\033[2m"; RST="\033[0m"; BOLD="\033[1m"

JSON_PATH = "sponsors_data.json"

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
]

EMAIL_RE = re.compile(r"\b[A-Za-z0-9][A-Za-z0-9._%+\-]*@[A-Za-z0-9.\-]+\.[A-Za-z]{2,10}\b")
PHONE_RE = re.compile(
    r"(?:\+54[\s\-]?9?[\s\-]?\d{2,4}[\s\-]?\d{4}[\s\-]?\d{4}"
    r"|(?:0\d{1,4})[\s\-]?\d{4}[\s\-]?\d{4}"
    r"|(?:\(0\d{2,4}\))[\s\-]?\d{4}[\s\-]?\d{4}"
    r"|0800[\s\-]\d{3}[\s\-]\d{4})"
)
CARGO_RE = re.compile(
    r"(Director[a]?|Gerente|Manager|Brand Manager|CMO|Jefe[a]?|"
    r"Coordinador[a]?|Responsable|VP\s|Encargado[a]?|CEO|Presidenta?)",
    re.IGNORECASE,
)

SKIP_DOMAINS  = {"gmail.com","hotmail.com","yahoo.com","outlook.com","icloud.com",
                 "aol.com","example.com","test.com","domain.com","sentry.io","wixpress.com"}
SKIP_PREFIXES = {"sentry","noreply","no-reply","admin","test","example","bounce","info",
                 "contacto","contact","hola","ventas","comercial"}

# Nombres genéricos: no aplicar guessing
GENERIC_NAMES = {"área comercial","area comercial","contacto comercial","marketing",
                 "prensa","comunicaciones","rrpp","información","informacion"}

# ── SESSION HTTP ────────────────────────────────────────
SESSION = requests.Session()
def rotate_ua():
    SESSION.headers["User-Agent"] = random.choice(USER_AGENTS)
    SESSION.headers.update({
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
    })

def jitter(lo=1.5, hi=3.5):
    time.sleep(random.uniform(lo, hi))

# ── HELPERS ─────────────────────────────────────────────
def clean_email(e: str):
    e = e.lower().strip()
    if not (6 <= len(e) <= 100): return None
    dom = e.split("@")[-1]; pre = e.split("@")[0]
    if dom in SKIP_DOMAINS: return None
    if pre in SKIP_PREFIXES: return None
    if re.search(r"\.(png|jpg|gif|svg|mp4|webp|ico|pdf)$", dom): return None
    return e

def extract_emails(text: str):
    return [c for c in (clean_email(e) for e in EMAIL_RE.findall(text)) if c]

def extract_phones(text: str):
    return [p.strip() for p in PHONE_RE.findall(text) if len(re.sub(r"[^\d]","",p)) >= 8][:3]

def get_domain(url: str):
    try: return urlparse(url).netloc.replace("www.","")
    except: return None

def normalize(name: str) -> str:
    nfkd = unicodedata.normalize("NFKD", name or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()

def safe_fetch(url: str, timeout=12) -> str | None:
    for attempt in range(2):
        try:
            rotate_ua()
            r = SESSION.get(url, timeout=timeout, allow_redirects=True)
            if r.status_code == 200: return r.text
        except requests.RequestException:
            if attempt == 0: time.sleep(3)
    return None

# ── DUCKDUCKGO ──────────────────────────────────────────
def ddg(query: str, n=5) -> list[dict]:
    """Búsqueda con DuckDuckGo — sin rate-limit agresivo como Google."""
    if not HAS_DDG:
        return []
    try:
        with DDGS() as d:
            raw = list(d.text(query, max_results=n))
        return [{"url": r.get("href",""), "title": r.get("title",""), "snippet": r.get("body","")} for r in raw]
    except Exception as e:
        print(f"  {Y}[DDG] {e}{RST}")
        return []

SOCIAL_DIRECTORY_DOMAINS = {
    "facebook.com","instagram.com","linkedin.com","twitter.com","x.com",
    "youtube.com","wikipedia.org","mercadolibre.com","mercadolibre.com.ar",
    "paginasamarillas.com.ar","guiaz.com.ar","indeed.com","glassdoor.com",
    "google.com","maps.google.com","tiktok.com","pinterest.com",
    "bing.com","startpage.com","yahoo.com","duckduckgo.com","ecosia.org",
    "ask.com","baidu.com","qwant.com","cybo.com","dnb.com","grokipedia.com",
    "docs.rs","younow.com","rocketreach.co","todosnegocios.com","dunsguide.com",
    "cylex.com.ar","paginasamarillas.com","infoisinfo.com.ar","indicadores.ar",
}

STOPWORDS_BRAND = {"sa","srl","s","a","de","del","la","el","los","las","y","hnos","group","argentina"}

def domain_matches_brand(domain: str, brand: str) -> bool:
    """Exige que el dominio tenga relación real con el nombre de la marca."""
    root_flat = re.sub(r"[^a-z0-9]", "", normalize(domain))
    words = [w for w in normalize(brand).split() if w not in STOPWORDS_BRAND and len(w) >= 4]
    if not words:
        words = [w for w in normalize(brand).split() if w not in STOPWORDS_BRAND]
    return any(w in root_flat for w in words)

def discover_website(brand: str):
    """Intenta encontrar el sitio oficial de la marca via DuckDuckGo."""
    for r in ddg(f'"{brand}" Argentina sitio oficial', n=5):
        dom = get_domain(r["url"])
        if not dom: continue
        root = dom.split("/")[0]
        if any(root == d or root.endswith("." + d) for d in SOCIAL_DIRECTORY_DOMAINS):
            continue
        if not domain_matches_brand(root, brand):
            continue
        return f"{urlparse(r['url']).scheme}://{dom}"
    jitter(1, 2)
    return None

# ── WEBSITE SCRAPER ─────────────────────────────────────
def scrape_website(url: str):
    if not url: return [], []
    base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    all_em, all_ph = [], []
    for path in ["", "/contacto", "/contact", "/nosotros", "/institucional", "/prensa"]:
        target = (base + path) if path else url
        html = safe_fetch(target)
        if not html: jitter(1, 2); continue
        soup = BeautifulSoup(html, "lxml")
        for t in soup(["script","style","noscript"]): t.decompose()
        text = soup.get_text(" ", strip=True)
        em = extract_emails(text); ph = extract_phones(text)
        all_em.extend(em); all_ph.extend(ph)
        if em: break
        jitter(1, 2.5)

    # Priorizar emails del dominio de la empresa
    dom_root = (get_domain(url) or "").split(".")[0]
    company  = [e for e in dict.fromkeys(all_em) if dom_root and dom_root in e]
    others   = [e for e in dict.fromkeys(all_em) if e not in company]
    # Excluir emails genéricos de "company"
    company  = [e for e in company if e.split("@")[0] not in SKIP_PREFIXES]
    return (company + others)[:3], list(dict.fromkeys(all_ph))[:3]

# ── LINKEDIN via DDG ────────────────────────────────────
def search_linkedin(brand: str) -> list[dict]:
    queries = [
        f'site:linkedin.com/in/ "{brand}" Argentina director marketing',
        f'site:linkedin.com/in/ "{brand}" Argentina gerente marketing OR "brand manager"',
    ]
    found = []; seen = set()
    for q in queries:
        for r in ddg(q, n=4):
            url = r["url"]
            if "linkedin.com/in/" not in url or url in seen: continue
            seen.add(url)
            name = r["title"].split(" | ")[0].split(" - ")[0].strip()
            snip = r["snippet"]
            m = CARGO_RE.search(snip)
            title = m.group(0).strip() if m else "Ver perfil LinkedIn"
            found.append({"name": name, "title": title[:100], "url": url})
        jitter(1.5, 3)
    return found[:3]

# ── INSTAGRAM via DDG ───────────────────────────────────
def search_instagram(brand: str):
    for r in ddg(f'{brand} Argentina site:instagram.com', n=4):
        url = r["url"]
        if "instagram.com/" not in url: continue
        path = urlparse(url).path.strip("/")
        if path and "/" not in path and len(path) < 40 and not path.startswith("p/"):
            return f"@{path}", url
    jitter(1, 2)
    return None, None

# ── INSTAGRAM BIO SCRAPER ───────────────────────────────
def scrape_instagram_bio(handle: str):
    """
    Intenta extraer email/teléfono del bio público de Instagram.
    Instagram bloquea agresivamente — funciona en ~30-40% de los casos.
    """
    h = handle.replace("@", "").strip()
    if not h: return [], []
    html = safe_fetch(f"https://www.instagram.com/{h}/")
    if not html: return [], []

    emails, phones = [], []

    # Intentar extraer del JSON embebido en la página
    bio_match = re.search(r'"biography"\s*:\s*"([^"]{0,500})"', html)
    if bio_match:
        bio = bio_match.group(1).replace("\\n", " ").replace("\\u0040", "@")
        emails = extract_emails(bio)
        phones = extract_phones(bio)

    # Buscar email en meta tags
    if not emails:
        soup = BeautifulSoup(html, "lxml")
        for tag in soup.find_all("meta"):
            content = tag.get("content", "")
            emails.extend(extract_emails(content))
            phones.extend(extract_phones(content))

    return list(dict.fromkeys(emails))[:2], list(dict.fromkeys(phones))[:2]

# ── FACEBOOK via DDG ────────────────────────────────────
def search_facebook(brand: str):
    for r in ddg(f'"{brand}" Argentina site:facebook.com', n=4):
        url = r["url"]
        if "facebook.com/" not in url: continue
        path = urlparse(url).path.strip("/")
        parts = path.split("/")
        skip = {"posts","photos","videos","groups","events","reels","watch"}
        if parts and parts[0] and parts[0] not in skip and len(parts) <= 2:
            return url
    jitter(1, 2)
    return None

# ── EMAIL GUESSING ──────────────────────────────────────
def parse_name(full_name: str):
    """Devuelve (first, last) normalizados sin acentos."""
    parts = normalize(full_name).split()
    if len(parts) < 2: return None, None
    return parts[0], parts[-1]

def email_patterns(first: str, last: str, domain: str) -> list[str]:
    """Genera los patrones de email más comunes para un nombre + dominio."""
    if not first or not last or not domain: return []
    f, l = first, last
    candidates = [
        f"{f}.{l}", f"{f[0]}.{l}", f"{f}{l[0]}", f"{f}{l}",
        f"{f[0]}{l}", f"{l}.{f}", f"{l}{f[0]}", f"{f}_{l}",
        f"{f}", f"{l}",
    ]
    seen = set(); result = []
    for c in candidates:
        c = re.sub(r"[^a-z0-9._-]", "", c)
        if c and len(c) >= 2 and c not in seen:
            seen.add(c); result.append(f"{c}@{domain}")
    return result

# ── SMTP VERIFICATION ───────────────────────────────────
_mx_cache: dict[str, str | None] = {}
_catchall_cache: dict[str, bool] = {}

def get_mx(domain: str) -> str | None:
    if domain in _mx_cache: return _mx_cache[domain]
    if not HAS_DNS: _mx_cache[domain]=None; return None
    try:
        records = dns.resolver.resolve(domain, "MX", lifetime=5)
        host = str(sorted(records, key=lambda r: r.preference)[0].exchange).rstrip(".")
        _mx_cache[domain] = host
    except Exception:
        _mx_cache[domain] = None
    return _mx_cache[domain]

def is_catchall(domain: str, mx: str) -> bool:
    if domain in _catchall_cache: return _catchall_cache[domain]
    test = f"zzz_noexiste_xyz_{random.randint(1000,9999)}@{domain}"
    result = _smtp_check(test, mx)
    ca = (result == "valid")
    _catchall_cache[domain] = ca
    return ca

def _smtp_check(email: str, mx: str, timeout=8) -> str:
    """'valid' | 'invalid' | 'unknown'"""
    try:
        with smtplib.SMTP(timeout=timeout) as s:
            s.connect(mx, 25)
            s.ehlo("mail.test")
            s.mail("check@mail.test")
            code, _ = s.rcpt(email)
            s.quit()
            if code == 250: return "valid"
            if code in (550,551,553,554): return "invalid"
            return "unknown"
    except smtplib.SMTPConnectError: return "blocked"
    except Exception: return "error"

def verify_email(email: str) -> str:
    """Devuelve 'verified'|'possible'|'invalid'|'unverified'"""
    domain = email.split("@")[1]
    mx = get_mx(domain)
    if not mx: return "unverified"
    if is_catchall(domain, mx): return "possible"
    result = _smtp_check(email, mx)
    if result == "valid": return "verified"
    if result == "invalid": return "invalid"
    return "unverified"

def guess_contact_email(contact: dict, domain: str, use_smtp: bool) -> tuple[str | None, str]:
    """
    Dado un contacto con nombre y el dominio de la empresa,
    prueba patrones de email y verifica cuál existe.
    Devuelve (email, status).
    """
    name = contact.get("name", "")
    if not name or name.lower() in GENERIC_NAMES: return None, ""
    first, last = parse_name(name)
    if not first or not last: return None, ""

    patterns = email_patterns(first, last, domain)
    if not patterns: return None, ""

    if not use_smtp:
        # Sin verificación: devolver el patrón más probable
        return patterns[0], "guessed"

    mx = get_mx(domain)
    if not mx:
        return patterns[0], "guessed"

    catchall = is_catchall(domain, mx)

    for email in patterns:
        result = _smtp_check(email, mx)
        if result == "valid":
            status = "possible" if catchall else "verified"
            return email, status
        if result == "invalid":
            continue
        if result == "blocked":
            # Puerto 25 bloqueado, devolver primer patrón
            return patterns[0], "guessed"
        # unknown/error → probar siguiente
        time.sleep(0.3)

    return None, ""

# ── SCRAPING COMPLETO POR MARCA ─────────────────────────
def scrape_brand(brand: dict, use_smtp: bool = True) -> dict:
    name    = brand["name"]
    website = brand.get("website")

    print(f"\n  {Y}{'━'*54}{RST}")
    print(f"  {BOLD}{W}{name.upper():<32}{RST} {DIM}{brand.get('industry','')}{RST}")
    print(f"  {Y}{'━'*54}{RST}")

    if not website:
        print(f"  {C}🔎 Buscando sitio oficial…{RST}", end=" ", flush=True)
        website = discover_website(name)
        if website:
            brand["website"] = website
            print(f"{G}✓ {website}{RST}")
        else:
            print(f"{DIM}no encontrado{RST}")
        jitter(1, 2)

    domain = get_domain(website)

    res = {
        "web_emails": [], "web_phones": [],
        "ddg_emails": [], "linkedin": [],
        "instagram": brand.get("instagram"), "instagram_url": None,
        "instagram_bio_emails": [], "instagram_bio_phones": [],
        "facebook_url": None, "guessed_emails": [],
        "sources": [],
    }

    # 1. Sitio web ──────────────────────────────────────
    if website:
        print(f"  {C}🌐 Sitio web…{RST}", end=" ", flush=True)
        em, ph = scrape_website(website)
        res["web_emails"] = em; res["web_phones"] = ph
        res["sources"].append("Sitio web")
        if em or ph:
            print(f"{G}✓{RST}")
            for e in em: print(f"    {G}✉  {e}{RST}")
            for p in ph: print(f"    {G}📱 {p}{RST}")
        else:
            print(f"{DIM}sin datos{RST}")
        jitter()

    # 2. LinkedIn via DuckDuckGo ─────────────────────────
    print(f"  {B}💼 LinkedIn…{RST}", end=" ", flush=True)
    li = search_linkedin(name)
    res["linkedin"] = li
    if li:
        print(f"{G}✓ {len(li)} perfil(es){RST}")
        for c in li: print(f"    {B}→ {c['name']}  {DIM}{c['title'][:55]}{RST}")
    else:
        print(f"{DIM}sin resultados{RST}")
    res["sources"].append("LinkedIn")

    # 3. Instagram ──────────────────────────────────────
    print(f"  {M}📸 Instagram…{RST}", end=" ", flush=True)
    handle, ig_url = search_instagram(name)
    if handle:
        res["instagram"] = handle; res["instagram_url"] = ig_url
        res["sources"].append("Instagram")
        print(f"{G}✓ {handle}{RST}")
        # Bio scraping
        print(f"     {DIM}→ Leyendo bio…{RST}", end=" ", flush=True)
        bio_em, bio_ph = scrape_instagram_bio(handle)
        res["instagram_bio_emails"] = bio_em
        res["instagram_bio_phones"] = bio_ph
        if bio_em or bio_ph:
            print(f"{G}✓{RST}")
            for e in bio_em: print(f"       {M}✉  {e}{RST}")
            for p in bio_ph: print(f"       {M}📱 {p}{RST}")
        else:
            print(f"{DIM}sin contacto en bio{RST}")
        jitter()
    else:
        print(f"{DIM}sin resultados{RST}")

    # 4. Facebook ───────────────────────────────────────
    print(f"  {B}📘 Facebook…{RST}", end=" ", flush=True)
    fb = search_facebook(name)
    if fb:
        res["facebook_url"] = fb; res["sources"].append("Facebook")
        print(f"{G}✓{RST}")
    else:
        print(f"{DIM}sin resultados{RST}")

    # 5. Email guessing + verificación SMTP ────────────
    if domain:
        contacts = brand.get("contacts", [])
        has_email = [c for c in contacts if c.get("email")]
        no_email  = [c for c in contacts if not c.get("email")]
        guessed   = []

        if no_email:
            smtp_lbl = "verificando SMTP" if use_smtp else "sin verificación"
            print(f"  {M}🎯 Email guessing ({smtp_lbl})…{RST}")
            for c in no_email:
                cname = c.get("name","")
                if cname.lower() in GENERIC_NAMES: continue
                email, status = guess_contact_email(c, domain, use_smtp)
                if email:
                    icon = f"{G}✓ verified{RST}" if status=="verified" else f"{Y}~ {status}{RST}"
                    print(f"    {icon}  {email}  {DIM}({cname}){RST}")
                    guessed.append({"contact_name": cname, "email": email, "status": status})
                else:
                    print(f"    {DIM}→ {cname}: sin patrón válido{RST}")
                jitter(0.5, 1.5)

        res["guessed_emails"] = guessed

    return res

# ── MERGE ───────────────────────────────────────────────
def merge(brand: dict, r: dict) -> dict:
    all_em = list(dict.fromkeys(r["web_emails"] + r["instagram_bio_emails"]))
    all_ph = list(dict.fromkeys(r["web_phones"] + r["instagram_bio_phones"]))

    # Actualizar contactos existentes sin email/teléfono
    for c in brand["contacts"]:
        if not c.get("email") and all_em:
            c["email"] = all_em.pop(0)
            c.setdefault("data_sources",[]).append("Sitio web (scraping)")
        if not c.get("phone") and all_ph:
            c["phone"] = all_ph[0]
            c.setdefault("data_sources",[]).append("Sitio web (scraping)")

    # Aplicar emails guessed a sus contactos por nombre
    for g in r.get("guessed_emails", []):
        for c in brand["contacts"]:
            if c.get("name","").lower() == g["contact_name"].lower() and not c.get("email"):
                c["email"] = g["email"]
                src = f"Email guessing ({g['status']})"
                c.setdefault("data_sources",[]).append(src)
                break

    # Agregar perfiles LinkedIn nuevos
    existing_names = {c["name"].lower() for c in brand["contacts"]}
    existing_urls  = {c.get("linkedin","") for c in brand["contacts"]}
    for li in r.get("linkedin", []):
        lname = li["name"].strip()
        lurl  = li["url"]
        if (lname.lower() in existing_names or lurl in existing_urls
                or len(brand["contacts"]) >= 3 or len(lname) < 4):
            continue
        t = li["title"].lower()
        if any(x in t for x in ["director","cmo","vp "]):
            score, reason = 4, "Director/a encontrado via LinkedIn"
        elif any(x in t for x in ["gerente","manager","brand"]):
            score, reason = 3, "Gerente encontrado via LinkedIn"
        else:
            score, reason = 2, "Perfil LinkedIn — cargo a verificar"

        brand["contacts"].append({
            "name": lname, "title": li["title"][:100],
            "email": None, "phone": None, "whatsapp": None,
            "linkedin": lurl, "instagram": None,
            "score": score, "score_reason": reason,
            "data_sources": ["LinkedIn", "DuckDuckGo"],
        })
        existing_names.add(lname.lower()); existing_urls.add(lurl)

    # Después de agregar nuevos perfiles, intentar guessing también para ellos
    # (ya pasamos por guessing arriba con los existentes; los nuevos de LinkedIn
    #  no tienen email — el usuario puede re-ejecutar solo --id para refinar)

    # Instagram
    if r.get("instagram") and not brand.get("instagram"):
        brand["instagram"] = r["instagram"]

    brand["scraped_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    brand["contacts"].sort(key=lambda c: c.get("score",0), reverse=True)
    return brand

# ── I/O ─────────────────────────────────────────────────
def load_json():
    if not os.path.exists(JSON_PATH):
        print(f"{R}[ERROR] No se encontró {JSON_PATH}{RST}"); sys.exit(1)
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(data):
    data["last_updated"] = datetime.now().strftime("%Y-%m-%d")
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  {G}💾 Guardado en {JSON_PATH}{RST}")

# ── CLI ──────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="TC Prospects Scraper v3.0")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--id",      type=int, metavar="N",   help="Scrape marca ID N")
    grp.add_argument("--name",    type=str, metavar="X",   help="Scrape por nombre")
    grp.add_argument("--missing", action="store_true",     help="Solo marcas sin email")
    grp.add_argument("--range",   type=str, metavar="A-B",  help="Rango de IDs, ej. 76-273")
    grp.add_argument("--ids",     type=str, metavar="A,B,C",help="Lista de IDs separados por coma")
    parser.add_argument("--test",    action="store_true",  help="Sin guardar cambios")
    parser.add_argument("--no-smtp", action="store_true",  help="Desactivar verificación SMTP (más rápido)")
    parser.add_argument("--delay",   type=float, default=4,help="Segundos extra entre marcas")
    args = parser.parse_args()

    use_smtp = not args.no_smtp and HAS_DNS

    print(f"\n{BOLD}{Y}{'═'*58}{RST}")
    print(f"{BOLD}{Y}  TC PROSPECTS SCRAPER  v3.0{RST}")
    print(f"{DIM}  DuckDuckGo · Sitios web · Instagram bio · Email guessing{RST}")
    if use_smtp:
        print(f"{DIM}  Verificación SMTP: {G}activa{RST}")
    else:
        reason = "dnspython no instalado" if not HAS_DNS else "--no-smtp"
        print(f"{DIM}  Verificación SMTP: {Y}desactivada ({reason}){RST}")
    print(f"{BOLD}{Y}{'═'*58}{RST}\n")

    data   = load_json()
    brands = data["brands"]

    if args.id:
        to_do = [b for b in brands if b["id"] == args.id]
        if not to_do: print(f"{R}[!] ID {args.id} no encontrado{RST}"); sys.exit(1)
    elif args.name:
        to_do = [b for b in brands if args.name.lower() in b["name"].lower()]
        if not to_do: print(f"{R}[!] '{args.name}' no encontrado{RST}"); sys.exit(1)
    elif args.missing:
        to_do = [b for b in brands if not any(c.get("email") for c in b["contacts"])]
        print(f"{Y}→ {len(to_do)} marcas sin email{RST}")
    elif args.range:
        lo, hi = (int(x) for x in args.range.split("-"))
        to_do = [b for b in brands if lo <= b["id"] <= hi]
        print(f"{Y}→ {len(to_do)} marcas en rango {lo}-{hi}{RST}")
    elif args.ids:
        wanted = {int(x) for x in args.ids.split(",")}
        to_do = [b for b in brands if b["id"] in wanted]
        print(f"{Y}→ {len(to_do)} marcas por ID{RST}")
    else:
        to_do = brands

    print(f"  Marcas: {Y}{len(to_do)}{RST}  |  Modo test: {Y}{'sí' if args.test else 'no'}{RST}  |  SMTP: {Y}{'sí' if use_smtp else 'no'}{RST}")
    print(f"{DIM}  [Ctrl+C para detener y guardar el progreso]{RST}")

    done = 0
    try:
        for i, brand in enumerate(to_do, 1):
            print(f"\n{DIM}[{i}/{len(to_do)}]{RST}", end="")
            scraped = scrape_brand(brand, use_smtp=use_smtp)

            if not args.test:
                updated = merge(brand, scraped)
                for j, b in enumerate(data["brands"]):
                    if b["id"] == brand["id"]:
                        data["brands"][j] = updated; break

            done += 1
            if not args.test and done % 5 == 0:
                save_json(data)

            if i < len(to_do):
                w = args.delay + random.uniform(2, 5)
                print(f"\n  {DIM}⏳ {w:.1f}s…{RST}")
                time.sleep(w)

    except KeyboardInterrupt:
        print(f"\n\n  {Y}[!] Detenido{RST}")

    if not args.test and done > 0:
        save_json(data)
        print(f"\n{G}{'═'*58}")
        print(f"  ✅  {done}/{len(to_do)} marcas procesadas")
        print(f"  📄  {JSON_PATH} actualizado")
        print(f"  🖥   Dashboard: python -m http.server 8080")
        print(f"{'═'*58}{RST}\n")
    elif args.test:
        print(f"\n{Y}  [Test] Sin cambios guardados.{RST}\n")

if __name__ == "__main__":
    main()
