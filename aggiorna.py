#!/usr/bin/env python3
"""Scarica meteo, borsa e notizie e li salva in data.json (eseguito da GitHub Actions)."""
import json
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

UA = {"User-Agent": "Mozilla/5.0 (dashboard iPad)"}


def scarica(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def meteo():
    url = ("https://api.open-meteo.com/v1/forecast?latitude=37.0755&longitude=15.2866"
           "&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,is_day"
           "&hourly=precipitation_probability,precipitation,weather_code"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset"
           "&timezone=Europe%2FRome&forecast_days=4")
    return json.loads(scarica(url))


TITOLI_BORSA = [
    ("S&P 500", "^GSPC"),
    ("FTSE MIB", "FTSEMIB.MI"),
    ("Palantir", "PLTR"),
    ("Dow Jones", "^DJI"),
]


def borsa():
    out = []
    for nome, sim in TITOLI_BORSA:
        try:
            url = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=1d&interval=1d" % urllib.parse.quote(sim)
            meta = json.loads(scarica(url))["chart"]["result"][0]["meta"]
            prezzo = meta.get("regularMarketPrice")
            prec = meta.get("chartPreviousClose") or meta.get("previousClose")
            var = round((prezzo - prec) / prec * 100, 2) if prezzo and prec else None
            out.append({"nome": nome, "valore": prezzo, "var": var})
        except Exception as e:  # un titolo che non risponde non blocca gli altri
            print("borsa", sim, e)
    return out


FEED = [
    ("BORSA", "Borsa Milano Piazza Affari"),
    ("JUVENTUS", "Juventus"),
    ("FERRARI", "Ferrari"),
]


def notizie(per_categoria=6):
    out = []
    for cat, q in FEED:
        try:
            url = ("https://news.google.com/rss/search?q=%s+when:2d&hl=it&gl=IT&ceid=IT:it"
                   % urllib.parse.quote(q))
            root = ET.fromstring(scarica(url))
            n = 0
            for item in root.iter("item"):
                titolo = (item.findtext("title") or "").strip()
                fonte = (item.findtext("source") or "").strip()
                if fonte and titolo.endswith(" - " + fonte):
                    titolo = titolo[: -len(" - " + fonte)]
                if not titolo:
                    continue
                link = (item.findtext("link") or "").strip()
                out.append({"cat": cat, "titolo": titolo, "fonte": fonte, "link": link})
                n += 1
                if n >= per_categoria:
                    break
        except Exception as e:
            print("notizie", cat, e)
    # alterna le categorie: borsa, juve, ferrari, borsa, ...
    per_cat = {}
    for x in out:
        per_cat.setdefault(x["cat"], []).append(x)
    misto = []
    for i in range(per_categoria):
        for cat, _ in FEED:
            lista = per_cat.get(cat, [])
            if i < len(lista):
                misto.append(lista[i])
    return misto


# ---------------- Juventus e Ferrari ----------------
from zoneinfo import ZoneInfo
ROMA = ZoneInfo("Europe/Rome")
GG = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"]
MM = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
SQUADRE = {"Internazionale": "Inter", "Inter Milan": "Inter", "AC Milan": "Milan", "AS Roma": "Roma",
           "SS Lazio": "Lazio", "SSC Napoli": "Napoli", "Hellas Verona": "Verona", "Bayern Munich": "Bayern Monaco"}
COMP = {"Italian Serie A": "Serie A", "UEFA Champions League": "Champions League", "Coppa Italia": "Coppa Italia",
        "Italian Supercoppa": "Supercoppa", "UEFA Europa League": "Europa League", "Club Friendly": "Amichevole",
        "FIFA Club World Cup": "Mondiale per club"}


def quando(dt):
    d = dt.astimezone(ROMA)
    return "%s %d %s · %02d:%02d" % (GG[d.weekday()], d.day, MM[d.month - 1], d.hour, d.minute)


def data_iso(s):
    s = s.replace("Z", "+00:00")
    if len(s) == 22:  # 2026-12-14T19:45+00:00 senza secondi
        s = s[:16] + ":00" + s[16:]
    return datetime.fromisoformat(s)


def nome_squadra(n):
    return SQUADRE.get(n, n)


def juve():
    base = "https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/111/schedule"
    out = {}
    try:
        fx = json.loads(scarica(base + "?fixture=true")).get("events", [])
        fut = sorted(fx, key=lambda e: e["date"])
        if fut:
            e = fut[0]
            c = e["competitions"][0]
            casa = [t for t in c["competitors"] if t["homeAway"] == "home"][0]
            osp = [t for t in c["competitors"] if t["homeAway"] == "away"][0]
            dt = data_iso(e["date"])
            out["prossima"] = {
                "comp": COMP.get(e.get("league", {}).get("name", ""), e.get("league", {}).get("name", "")),
                "casa": nome_squadra(casa["team"]["displayName"]),
                "ospite": nome_squadra(osp["team"]["displayName"]),
                "ts": int(dt.timestamp() * 1000),
                "quando": quando(dt),
            }
    except Exception as ex:
        print("juve prossima", ex)
    try:
        rs = json.loads(scarica(base)).get("events", [])
        fatte = [e for e in rs if e["competitions"][0].get("status", {}).get("type", {}).get("completed")
                 or e.get("competitions")[0]["competitors"][0].get("score")]
        fatte.sort(key=lambda e: e["date"])
        if fatte:
            e = fatte[-1]
            c = e["competitions"][0]
            casa = [t for t in c["competitors"] if t["homeAway"] == "home"][0]
            osp = [t for t in c["competitors"] if t["homeAway"] == "away"][0]

            def gol(t):
                sc = t.get("score")
                return int(float(sc.get("value", 0))) if isinstance(sc, dict) else int(sc or 0)
            gc, go = gol(casa), gol(osp)
            juve_casa = casa["team"]["id"] == "111"
            gj, ga = (gc, go) if juve_casa else (go, gc)
            out["ultima"] = {
                "comp": COMP.get(e.get("league", {}).get("name", ""), e.get("league", {}).get("name", "")),
                "casa": nome_squadra(casa["team"]["displayName"]), "ospite": nome_squadra(osp["team"]["displayName"]),
                "gc": gc, "go": go, "esito": "V" if gj > ga else ("P" if gj < ga else "N"),
                "quando": quando(data_iso(e["date"])).split(" · ")[0],
            }
    except Exception as ex:
        print("juve ultima", ex)
    return out


GP = {"Australian": "d'Australia", "Chinese": "di Cina", "Japanese": "del Giappone", "Bahrain": "del Bahrein",
      "Saudi Arabian": "d'Arabia Saudita", "Miami": "di Miami", "Emilia Romagna": "dell'Emilia-Romagna",
      "Monaco": "di Monaco", "Spanish": "di Spagna", "Barcelona-Catalunya": "di Barcellona", "Canadian": "del Canada",
      "Austrian": "d'Austria", "British": "di Gran Bretagna", "Belgian": "del Belgio", "Hungarian": "d'Ungheria",
      "Dutch": "d'Olanda", "Italian": "d'Italia", "Azerbaijan": "dell'Azerbaigian", "Singapore": "di Singapore",
      "United States": "degli Stati Uniti", "Mexico City": "del Messico", "São Paulo": "del Brasile",
      "Las Vegas": "di Las Vegas", "Qatar": "del Qatar", "Abu Dhabi": "di Abu Dhabi", "Madrid": "di Madrid"}


def nome_gp(n):
    k = n.replace(" Grand Prix", "")
    return "GP " + GP.get(k, k)


def ferrari():
    api = "https://api.jolpi.ca/ergast/f1/"
    out = {}
    try:
        races = json.loads(scarica(api + "current/next.json"))["MRData"]["RaceTable"]["Races"]
        if not races:
            anno = datetime.now().year + 1
            tutte = json.loads(scarica(api + "%d.json" % anno))["MRData"]["RaceTable"]["Races"]
            races = tutte[:1]
        if races:
            r = races[0]
            dt = data_iso(r["date"] + "T" + (r.get("time") or "12:00:00Z"))
            out["prossima"] = {"nome": nome_gp(r["raceName"]), "ts": int(dt.timestamp() * 1000),
                               "quando": quando(dt), "circuito": r["Circuit"]["circuitName"]}
    except Exception as ex:
        print("f1 prossima", ex)
    try:
        r = json.loads(scarica(api + "current/last/results.json"))["MRData"]["RaceTable"]["Races"][0]
        piloti = [[x["Driver"]["familyName"], x["positionText"]] for x in r["Results"]
                  if x["Constructor"]["constructorId"] == "ferrari"]
        out["ultima"] = {"nome": nome_gp(r["raceName"]), "piloti": piloti}
    except Exception as ex:
        print("f1 ultima", ex)
    try:
        st = json.loads(scarica(api + "current/constructorStandings.json"))["MRData"]["StandingsTable"]
        lista = st["StandingsLists"][0]["ConstructorStandings"]
        for c in lista:
            if c["Constructor"]["constructorId"] == "ferrari":
                out["classifica"] = {"pos": int(c["position"]), "punti": c["points"], "anno": st.get("season")}
    except Exception as ex:
        print("f1 classifica", ex)
    return out


def main():
    try:
        precedente = json.load(open("data.json"))
    except Exception:
        precedente = {}
    dati = {"aggiornato": datetime.now(timezone(timedelta(hours=1))).strftime("%Y-%m-%dT%H:%M")}
    for chiave, funz in (("meteo", meteo), ("borsa", borsa), ("juve", juve), ("ferrari", ferrari)):
        try:
            v = funz()
            dati[chiave] = v if v else precedente.get(chiave)
        except Exception as e:
            print(chiave, e)
            dati[chiave] = precedente.get(chiave)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(dati, f, ensure_ascii=False, separators=(",", ":"))
    # compatibilità con la versione precedente della pagina
    if dati.get("meteo"):
        with open("meteo.json", "w", encoding="utf-8") as f:
            json.dump(dati["meteo"], f, separators=(",", ":"))


if __name__ == "__main__":
    main()
