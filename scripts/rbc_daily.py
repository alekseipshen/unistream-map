#!/usr/bin/env python3
"""Ежедневная сводка автообновления РБК в Command Center (топик Automation).

Таймер unistream-rbc-daily.timer, 16:55 UTC = 19:55 МСК: все кассы ещё открыты (самая ранняя
закрывается в 20:00), поэтому «касса выключена» в это время — настоящая проблема.

Источник — состояние rbc_sync.py (последнее, что он видел по каждой кассе, не старше ~30 мин)
и журнал записей unistream-history/rbc_sync_log.csv. Сам в РБК не ходит.

--dry-run: печатает сообщение, ничего не отправляет.
"""
import csv
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rbc_sync  # noqa: E402  (SYNC, пути, MSK)

SENDER = Path("/root/My-Digital-Brain/scripts/weekly-loop/tg_send.py")
TITLE = "ЮНИСТРИМ · курсы на РБК за день"


def build():
    msk = rbc_sync.MSK
    today = datetime.now(msk).date()
    try:
        state = json.loads(rbc_sync.STATE.read_text())
    except (OSError, ValueError) as e:
        return "unknown", f"нет состояния скрипта: {type(e).__name__}", ""

    writes, starts = [], []
    if rbc_sync.SYNC_LOG.exists():
        for r in csv.DictReader(rbc_sync.SYNC_LOG.open(encoding="utf-8")):
            at = datetime.fromisoformat(r["at_utc"]).astimezone(msk)
            if at.date() != today:
                continue
            writes.append((at, r["branch"], r["result"]))
            if r["changes"].startswith("start"):
                starts.append(at)

    errors, stopped, pending, manual, ok = [], [], [], [], []
    for num in sorted(rbc_sync.SYNC):
        st = state.get("sync", {}).get(num, {})
        info = st.get("last_info") or {}
        if info.get("error") or (st.get("settled") is False and info.get("error")):
            errors.append(f"{num}: {info['error'][:120]}")
        elif not info.get("running"):
            stopped.append(num)
        elif info.get("in_sync"):
            ok.append(num)
        elif info.get("manual"):
            manual.append(f"{num}: " + "; ".join(info.get("pending") or []))
        else:
            pending.append(f"{num}: " + "; ".join(info.get("pending") or []))

    paused = rbc_sync.PAUSE_FILE.exists()
    lines = [f"Касс в автообновлении: {len(rbc_sync.SYNC)}, совпадают с сайтом: {len(ok)}.",
             f"Записей на РБК за день: {len(writes)}"
             + (f" (касс: {len({w[1] for w in writes})})" if writes else "") + "."]
    if starts:
        lines.append(f"Утром включено касс: {len(starts)}, первая в {min(starts):%H:%M}.")
    if paused:
        lines.append("Автообновление на паузе (файл state/PAUSE).")
    if stopped:
        lines.append("Выключены на РБК: " + ", ".join(stopped) + ".")
    if pending:
        lines.append("Расходятся с сайтом:\n" + "\n".join(pending))
    if manual:
        lines.append("Правили на РБК вручную, скрипт не трогает:\n" + "\n".join(manual))
    if errors:
        lines.append("Ошибки:\n" + "\n".join(errors))
    if state.get("fail_streak"):
        lines.append(f"Сбоев подряд на последнем прогоне: {state['fail_streak']}.")

    if errors or stopped or pending or paused:
        bad = len(errors) + len(stopped) + len(pending)
        summary = (f"Есть что проверить: {bad} касс из {len(rbc_sync.SYNC)} не в порядке."
                   if bad else "Автообновление стоит на паузе.")
        return "fail", summary, "\n".join(lines)
    summary = f"Все {len(rbc_sync.SYNC)} касс на РБК совпадают с сайтом банка" + (
        f", {len(manual)} правили вручную." if manual else ".")
    return "ok", summary, "\n".join(lines)


def main():
    verdict, summary, body = build()
    if "--dry-run" in sys.argv:
        print(verdict, "|", summary, "\n" + body)
        return
    subprocess.run([sys.executable, str(SENDER), "--kind", "automation", "--verdict", verdict,
                    "--title", TITLE, "--summary", summary, "--text", body or summary],
                   check=True, timeout=60)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:              # noqa: BLE001 — сводка не пришла: скажем почему
        subprocess.run([sys.executable, str(SENDER), "--kind", "automation", "--verdict", "unknown",
                        "--title", TITLE, "--summary", "Сводку собрать не удалось.",
                        "--text", f"{type(e).__name__}: {str(e)[-300:]}"], timeout=60)
        raise
