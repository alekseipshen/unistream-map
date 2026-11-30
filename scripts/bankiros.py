#!/usr/bin/env python3
"""Банкирос: курсы ЮНИСТРИМ берёт парсером из общей Google-таблицы банка «Курс валют».

Таблица 1K1pfOC_m0L7aT3G1uzDTCWgAdCzfEa9reFg-8wneD8M, лист Total (владелец abrodskij5@gmail.com,
ведут менеджеры банка). Колонки: A менеджер, B тел., C «ОО №… (адрес)» — НЕ менять, иначе
отваливается парсер Банкироса, D валюта, E покупка, F продажа, G город, H номинал
(TRY 10, KZT/AMD 100). Пишем через Sheets API токеном al.pshen.marketing@gmail.com
(config/.oauth2.drive-marketing.json, scope spreadsheets добавлен 30.11.2026).

Пока это только клиент (чтение/запись диапазона); логика синхронизации — после ответов Игоря,
какие блоки строк считать правильными (у 004, 011, 027, 198, 211 их по два).
"""
import json
import urllib.error
import urllib.parse
import urllib.request

SHEET_ID = "1K1pfOC_m0L7aT3G1uzDTCWgAdCzfEa9reFg-8wneD8M"
TAB = "Total"
TOKEN_FILE = "/root/My-Digital-Brain/config/.oauth2.drive-marketing.json"
API = "https://sheets.googleapis.com/v4/spreadsheets"


def access_token():
    with open(TOKEN_FILE) as f:
        t = json.load(f)
    body = urllib.parse.urlencode({"client_id": t["client_id"], "client_secret": t["client_secret"],
                                   "refresh_token": t["refresh_token"],
                                   "grant_type": "refresh_token"}).encode()
    return json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data=body, timeout=30))["access_token"]


def _call(method, url, token, body=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {token}",
                                          "Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Sheets API {e.code}: {e.read().decode('utf-8', 'replace')[:400]}")


def read(token, rng=f"{TAB}!A1:H2000"):
    q = urllib.parse.quote(rng)
    return _call("GET", f"{API}/{SHEET_ID}/values/{q}?valueRenderOption=FORMATTED_VALUE", token).get("values", [])


def can_edit(token):
    """Есть ли у нашего аккаунта право редактора (Drive capabilities)."""
    r = _call("GET", f"https://www.googleapis.com/drive/v3/files/{SHEET_ID}?fields=capabilities(canEdit)", token)
    return r.get("capabilities", {}).get("canEdit", False)


def write_cells(token, updates):
    """updates: [(«Total!E540», значение), …] — одним batchUpdate, USER_ENTERED (как руками)."""
    data = [{"range": r, "values": [[v]]} for r, v in updates]
    return _call("POST", f"{API}/{SHEET_ID}/values:batchUpdate", token,
                 {"valueInputOption": "USER_ENTERED", "data": data})


if __name__ == "__main__":
    tok = access_token()
    rows = read(tok)
    print("строк в листе:", len(rows), "| право редактора:", can_edit(tok))
