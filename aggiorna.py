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


def main():
    try:
        precedente = json.load(open("data.json"))
    except Exception:
        precedente = {}
    dati = {"aggiornato": datetime.now(timezone(timedelta(hours=1))).strftime("%Y-%m-%dT%H:%M")}
    for chiave, funz in (("meteo", meteo), ("borsa", borsa), ("notizie", notizie)):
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
