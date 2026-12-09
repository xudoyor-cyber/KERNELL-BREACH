import argparse
import csv
import html
import json
import random
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_LOG = BASE_DIR / "telemetry_log.jsonl"
DEMO_LOG = BASE_DIR / "demo_telemetry.jsonl"
OUT_DIR = BASE_DIR / "charts"

LEVEL_NAMES = {
    1: "1. Холодный старт",
    2: "2. Шквал огня",
    3: "3. Свой — Чужой",
    4: "4. Джаггернаут",
    5: "5. Осада шлюза",
    6: "6. Фильтр угроз",
    7: "7. Приоритеты",
    8: "8. Матрица брони",
    9: "9. Синхр. роя",
    10: "10. Шторм Роя",
}

ERROR_LABELS = {
    "infinite_loop": "Бесконечный цикл (while)",
    "syntax_assign_in_cond": "Путаница = и ==",
    "syntax_missing_colon": "Пропущено двоеточие :",
    "syntax_indent": "Ошибка отступов",
    "friendly_fire": "Дружественный огонь",
    "shield_ricochet": "Рикошет о щит",
    "low_energy": "Нехватка энергии",
    "no_power": "Нет питания (power)",
    "targets_left_boss": "Фикс. цикл против босса",
    "targets_left": "Не все цели сбиты",
    "missed_capsule": "Упущена капсула",
    "name_error": "Опечатка в имени (NameError)",
    "attribute_error": "Неверный метод (AttrError)",
    "syntax_generic": "Прочий синтаксис",
    "decoy_trap": "Попадание в Decoy",
    "priority_breach": "Нарушение приоритета",
    "wrong_weapon": "Неверное оружие (dict)",
    "wrong_role": "Ошибка роли дрона",
    "key_error": "Ключ не найден (KeyError)",
}


def generate_demo_log(path: Path, n_sessions: int = 50) -> None:
    """Генерирует реалистичный датасет по 10 уровням для проверки графиков до живых тестов."""
    rng = random.Random(42)
    base_time = datetime.now(timezone.utc) - timedelta(days=2)
    rows: list[dict] = []

    level_errors = {
        1: ["no_power", "syntax_generic", "name_error"],
        2: ["targets_left", "syntax_missing_colon", "syntax_indent"],
        3: ["friendly_fire", "syntax_assign_in_cond", "missed_capsule"],
        4: ["infinite_loop", "targets_left_boss", "shield_ricochet"],
        5: ["low_energy", "shield_ricochet", "friendly_fire", "syntax_indent"],
        6: ["decoy_trap", "targets_left", "syntax_generic"],
        7: ["priority_breach", "syntax_generic", "targets_left"],
        8: ["wrong_weapon", "key_error", "syntax_generic"],
        9: ["wrong_role", "shield_ricochet", "missed_capsule"],
        10: ["priority_breach", "decoy_trap", "wrong_weapon", "wrong_role"],
    }
    ast_base = {1: 3, 2: 5, 3: 6, 4: 6, 5: 9, 6: 7, 7: 8, 8: 8, 9: 10, 10: 12}

    for s_idx in range(1, n_sessions + 1):
        sess_id = f"student_{s_idx:03d}"
        ts = base_time + timedelta(minutes=s_idx * 17)

        for lvl in range(1, 11):
            fails = 0
            err_counts: dict[str, int] = {}
            won_level = False

            for _ in range(1, 7):
                ts += timedelta(seconds=rng.randint(18, 55))
                prev_hint_tier = 0
                if fails >= 2:
                    prev_hint_tier = 2 if max(err_counts.values(), default=0) >= 3 else 1

                win_prob = max(0.16, 0.76 - lvl * 0.06)
                if prev_hint_tier == 1:
                    win_prob += 0.28
                elif prev_hint_tier == 2:
                    win_prob += 0.45

                if rng.random() < min(0.95, win_prob):
                    stars = rng.choices([1, 2, 3], weights=[15, 30, 55])[0]
                    rows.append({
                        "ts": ts.isoformat(),
                        "session_id": sess_id,
                        "level_id": lvl,
                        "won": True,
                        "stars": stars,
                        "effective_lines": rng.randint(2, 4 + lvl),
                        "ast_depth": ast_base[lvl] + rng.randint(0, 2),
                        "executed_steps": rng.randint(6, 20 * lvl),
                        "error_type": None,
                        "attempt_num": fails + 1,
                        "error_signature": None,
                        "hint_triggered": False,
                        "hint_tier": 0,
                    })
                    won_level = True
                    break

                fails += 1
                sig = rng.choice(level_errors[lvl])
                if err_counts and prev_hint_tier == 0 and rng.random() < 0.65:
                    sig = next(iter(err_counts.keys()))

                err_counts[sig] = err_counts.get(sig, 0) + 1
                rep = err_counts[sig]
                tier = 2 if rep >= 3 else (1 if (rep == 2 or fails >= 2) else 0)

                rows.append({
                    "ts": ts.isoformat(),
                    "session_id": sess_id,
                    "level_id": lvl,
                    "won": False,
                    "stars": 0,
                    "effective_lines": rng.randint(2, 4 + lvl),
                    "ast_depth": max(1, ast_base[lvl] - 1 + rng.randint(0, 2)),
                    "executed_steps": 120 if sig == "infinite_loop" else rng.randint(1, 15 * lvl),
                    "error_type": (
                        "SyntaxError" if sig.startswith("syntax")
                        else ("KeyError" if sig == "key_error"
                              else ("InfiniteLoop" if sig == "infinite_loop" else None))
                    ),
                    "attempt_num": fails,
                    "error_signature": sig,
                    "hint_triggered": tier > 0,
                    "hint_tier": tier,
                })

                if fails >= 3 and rng.random() < 0.22:
                    break

            if not won_level:
                break

    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_and_clean(path: Path) -> list[dict]:
    """Читает JSONL и приводит поля к единым типам без внешних C-зависимостей."""
    if not path.exists():
        raise FileNotFoundError(
            f"Файл {path} не найден. Запусти с флагом --demo или сыграй пару уровней в игре."
        )

    records: list[dict] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            raw = json.loads(line)
            records.append({
                "ts": str(raw.get("ts") or ""),
                "session_id": str(raw.get("session_id") or "anon"),
                "level_id": int(raw.get("level_id") or 1),
                "won": bool(raw.get("won", False)),
                "stars": int(raw.get("stars") or 0),
                "effective_lines": int(raw.get("effective_lines") or 0),
                "ast_depth": float(raw.get("ast_depth") or 0.0),
                "executed_steps": int(raw.get("executed_steps") or 0),
                "error_type": raw.get("error_type"),
                "error_signature": raw.get("error_signature"),
                "hint_triggered": bool(raw.get("hint_triggered", False)),
                "hint_tier": int(raw.get("hint_tier") or 0),
                "attempt_num": int(raw.get("attempt_num") or 1),
            })

    if not records:
        raise ValueError(f"Файл {path} пуст — сначала сделай несколько запусков в игре.")

    records.sort(key=lambda r: (r["session_id"], r["level_id"], r["ts"]))
    return records


def compute_metrics(records: list[dict]) -> dict:
    """Считает воронку, топ ошибок, эффективность подсказок до/после и AST-качество."""
    levels = sorted({r["level_id"] for r in records})

    # 1. Воронка по уровням
    funnel: list[dict] = []
    for lvl in levels:
        sub = [r for r in records if r["level_id"] == lvl]
        started = len({r["session_id"] for r in sub})
        completed = len({r["session_id"] for r in sub if r["won"]})
        comp_rate = round((completed / started * 100.0), 1) if started else 0.0
        funnel.append({
            "level_id": lvl,
            "label": LEVEL_NAMES.get(lvl, f"Уровень {lvl}"),
            "started": started,
            "completed": completed,
            "completion_rate": comp_rate,
            "dropoff_rate": round(100.0 - comp_rate, 1),
        })

    # 2. Топ сигнатур ошибок
    err_counter = Counter(r["error_signature"] for r in records if r["error_signature"])
    top_errors = err_counter.most_common(8)

    # 3. Эффективность подсказок «До / После»
    grouped: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for r in records:
        grouped[(r["session_id"], r["level_id"])].append(r)

    tier_stats: dict[int, dict[str, int]] = {
        0: {"samples": 0, "win_next": 0, "fix_error": 0},
        1: {"samples": 0, "win_next": 0, "fix_error": 0},
        2: {"samples": 0, "win_next": 0, "fix_error": 0},
    }

    for seq in grouped.values():
        for i in range(len(seq) - 1):
            curr = seq[i]
            nxt = seq[i + 1]
            if curr["won"]:
                continue
            tier = curr["hint_tier"] if curr["hint_tier"] in (0, 1, 2) else 0
            tier_stats[tier]["samples"] += 1
            if nxt["won"]:
                tier_stats[tier]["win_next"] += 1
            if nxt["won"] or nxt["error_signature"] != curr["error_signature"]:
                tier_stats[tier]["fix_error"] += 1

    tier_labels = {
        0: "До подсказки (Tier 0)",
        1: "После диагностики (Tier 1)",
        2: "После наводки (Tier 2)",
    }
    hints: list[dict] = []
    for tier in (0, 1, 2):
        st = tier_stats[tier]
        n = st["samples"]
        hints.append({
            "tier": tier,
            "label": tier_labels[tier],
            "samples": n,
            "win_next_pct": round(st["win_next"] / n * 100.0, 1) if n else 0.0,
            "fix_error_pct": round(st["fix_error"] / n * 100.0, 1) if n else 0.0,
        })

    hinted_pairs = {(r["session_id"], r["level_id"]) for r in records if r["hint_triggered"]}
    won_pairs = {(r["session_id"], r["level_id"]) for r in records if r["won"]}
    recovery_rate = round(len(hinted_pairs & won_pairs) / len(hinted_pairs) * 100.0, 1) if hinted_pairs else 0.0

    # 4. Качество кода (звёзды и средняя глубина AST среди лучших побед игроков)
    best_by_pair: dict[tuple[str, int], dict] = {}
    for r in records:
        if not r["won"]:
            continue
        key = (r["session_id"], r["level_id"])
        if key not in best_by_pair or r["stars"] > best_by_pair[key]["stars"]:
            best_by_pair[key] = r

    quality: list[dict] = []
    for lvl in levels:
        sub = [r for r in best_by_pair.values() if r["level_id"] == lvl]
        total = len(sub)
        quality.append({
            "level_id": lvl,
            "label": f"Ур. {lvl}",
            "star_1_pct": round(sum(1 for r in sub if r["stars"] == 1) / total * 100.0, 1) if total else 0.0,
            "star_2_pct": round(sum(1 for r in sub if r["stars"] == 2) / total * 100.0, 1) if total else 0.0,
            "star_3_pct": round(sum(1 for r in sub if r["stars"] == 3) / total * 100.0, 1) if total else 0.0,
            "avg_ast_depth": round(sum(r["ast_depth"] for r in sub) / total, 2) if total else 0.0,
        })

    return {
        "funnel": funnel,
        "top_errors": top_errors,
        "hints": hints,
        "quality": quality,
        "recovery_rate": recovery_rate,
        "total_runs": len(records),
        "unique_sessions": len({r["session_id"] for r in records}),
    }


def _svg_wrap(width: int, height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" style="background:#ffffff;font-family:Segoe UI,Arial,sans-serif;">'
        f"{body}</svg>"
    )


def render_funnel_svg(funnel: list[dict]) -> str:
    W, H = 760, 440
    L, R, T, B = 65, 30, 58, 70
    pw, ph = W - L - R, H - T - B
    max_y = max([r["started"] for r in funnel] + [5])
    max_y = ((max_y + 4) // 5) * 5

    parts = [
        f'<text x="{W/2}" y="30" text-anchor="middle" font-size="16" font-weight="700" fill="#1e293b">'
        f'1. Воронка прохождения и точки отвала по уровням</text>'
    ]

    for step in range(6):
        val = int(max_y * step / 5)
        y = T + ph - (ph * step / 5)
        parts.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="#e2e8f0" stroke-dasharray="4,4"/>')
        parts.append(f'<text x="{L-10}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#64748b">{val}</text>')

    n = max(1, len(funnel))
    slot = pw / n
    bw = min(24.0, slot * 0.34)

    for i, row in enumerate(funnel):
        cx = L + slot * (i + 0.5)
        h1 = (row["started"] / max_y) * ph
        h2 = (row["completed"] / max_y) * ph
        y1 = T + ph - h1
        y2 = T + ph - h2

        parts.append(f'<rect x="{cx - bw - 2:.1f}" y="{y1:.1f}" width="{bw:.1f}" height="{h1:.1f}" rx="3" fill="#4c78a8"/>')
        parts.append(f'<rect x="{cx + 2:.1f}" y="{y2:.1f}" width="{bw:.1f}" height="{h2:.1f}" rx="3" fill="#00b894"/>')
        parts.append(
            f'<text x="{cx + 2 + bw/2:.1f}" y="{y2 - 6:.1f}" text-anchor="middle" font-size="10.5" '
            f'font-weight="700" fill="#007961">{row["completion_rate"]:.0f}%</text>'
        )
        parts.append(f'<text x="{cx:.1f}" y="{T + ph + 20}" text-anchor="middle" font-size="11.5" fill="#334155">Ур.{row["level_id"]}</text>')

    # Легенда
    parts.append(f'<rect x="{L}" y="{H-26}" width="14" height="14" rx="2" fill="#4c78a8"/>')
    parts.append(f'<text x="{L+20}" y="{H-15}" font-size="12" fill="#334155">Начали уровень</text>')
    parts.append(f'<rect x="{L+155}" y="{H-26}" width="14" height="14" rx="2" fill="#00b894"/>')
    parts.append(f'<text x="{L+175}" y="{H-15}" font-size="12" fill="#334155">Прошли уровень (% конверсии)</text>')

    return _svg_wrap(W, H, "".join(parts))


def render_errors_svg(top_errors: list[tuple[str, int]]) -> str:
    W, H = 760, 440
    L, R, T, B = 235, 55, 58, 45
    pw, ph = W - L - R, H - T - B

    parts = [
        f'<text x="{W/2}" y="30" text-anchor="middle" font-size="16" font-weight="700" fill="#1e293b">'
        f'2. Топ частых ошибок игроков (AST + логика арены)</text>'
    ]

    if not top_errors:
        parts.append(f'<text x="{W/2}" y="{H/2}" text-anchor="middle" font-size="14" fill="#64748b">Ошибок пока не зафиксировано</text>')
        return _svg_wrap(W, H, "".join(parts))

    max_v = max(v for _, v in top_errors)
    row_h = ph / len(top_errors)
    bh = min(28.0, row_h * 0.65)

    for i, (sig, val) in enumerate(top_errors):
        cy = T + row_h * (i + 0.5)
        w_bar = (val / max_v) * pw
        label = html.escape(ERROR_LABELS.get(sig, sig))
        parts.append(f'<text x="{L-10}" y="{cy+4:.1f}" text-anchor="end" font-size="11.5" fill="#334155">{label}</text>')
        parts.append(f'<rect x="{L}" y="{cy - bh/2:.1f}" width="{w_bar:.1f}" height="{bh:.1f}" rx="4" fill="#e15759"/>')
        parts.append(f'<text x="{L + w_bar + 8:.1f}" y="{cy+4:.1f}" font-size="11.5" font-weight="700" fill="#b91c1c">{val}</text>')

    return _svg_wrap(W, H, "".join(parts))


def render_hints_svg(hints: list[dict], recovery_rate: float) -> str:
    W, H = 760, 440
    L, R, T, B = 65, 30, 58, 75
    pw, ph = W - L - R, H - T - B

    parts = [
        f'<text x="{W/2}" y="30" text-anchor="middle" font-size="15.5" font-weight="700" fill="#1e293b">'
        f'3. Эффективность подсказок «До / После» (Recovery Rate: {recovery_rate}%)</text>'
    ]

    for pct in (0, 25, 50, 75, 100):
        y = T + ph - (ph * pct / 100.0)
        parts.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="#e2e8f0" stroke-dasharray="4,4"/>')
        parts.append(f'<text x="{L-10}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#64748b">{pct}%</text>')

    slot = pw / 3
    bw = 46.0
    for i, row in enumerate(hints):
        cx = L + slot * (i + 0.5)
        h1 = (row["fix_error_pct"] / 100.0) * ph
        h2 = (row["win_next_pct"] / 100.0) * ph
        y1 = T + ph - h1
        y2 = T + ph - h2

        parts.append(f'<rect x="{cx - bw - 4:.1f}" y="{y1:.1f}" width="{bw:.1f}" height="{h1:.1f}" rx="4" fill="#f28e2b"/>')
        parts.append(f'<text x="{cx - bw/2 - 4:.1f}" y="{y1 - 6:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#b45309">{row["fix_error_pct"]:.0f}%</text>')

        parts.append(f'<rect x="{cx + 4:.1f}" y="{y2:.1f}" width="{bw:.1f}" height="{h2:.1f}" rx="4" fill="#00a8cc"/>')
        parts.append(f'<text x="{cx + bw/2 + 4:.1f}" y="{y2 - 6:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#0369a1">{row["win_next_pct"]:.0f}%</text>')

        parts.append(f'<text x="{cx:.1f}" y="{T + ph + 22}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#334155">{html.escape(row["label"])}</text>')

    parts.append(f'<rect x="{L}" y="{H-26}" width="14" height="14" rx="2" fill="#f28e2b"/>')
    parts.append(f'<text x="{L+20}" y="{H-15}" font-size="12" fill="#334155">Исправили ту же ошибку</text>')
    parts.append(f'<rect x="{L+210}" y="{H-26}" width="14" height="14" rx="2" fill="#00a8cc"/>')
    parts.append(f'<text x="{L+230}" y="{H-15}" font-size="12" fill="#334155">Победили на следующей попытке</text>')

    return _svg_wrap(W, H, "".join(parts))


def render_quality_svg(quality: list[dict]) -> str:
    W, H = 760, 440
    L, R, T, B = 65, 65, 58, 75
    pw, ph = W - L - R, H - T - B
    max_ast = max([r["avg_ast_depth"] for r in quality] + [12.0]) * 1.15

    parts = [
        f'<text x="{W/2}" y="30" text-anchor="middle" font-size="15.5" font-weight="700" fill="#1e293b">'
        f'4. Качество кода (AST-оценка) и средняя глубина дерева</text>'
    ]

    for pct in (0, 25, 50, 75, 100):
        y = T + ph - (ph * pct / 100.0)
        parts.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="#e2e8f0" stroke-dasharray="4,4"/>')
        parts.append(f'<text x="{L-10}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#64748b">{pct}%</text>')

    n = max(1, len(quality))
    slot = pw / n
    bw = min(38.0, slot * 0.58)
    line_pts = []

    for i, row in enumerate(quality):
        cx = L + slot * (i + 0.5)
        h1 = (row["star_1_pct"] / 100.0) * ph
        h2 = (row["star_2_pct"] / 100.0) * ph
        h3 = (row["star_3_pct"] / 100.0) * ph

        y1 = T + ph - h1
        y2 = y1 - h2
        y3 = y2 - h3

        parts.append(f'<rect x="{cx - bw/2:.1f}" y="{y1:.1f}" width="{bw:.1f}" height="{h1:.1f}" fill="#ff7675"/>')
        parts.append(f'<rect x="{cx - bw/2:.1f}" y="{y2:.1f}" width="{bw:.1f}" height="{h2:.1f}" fill="#fdcb6e"/>')
        parts.append(f'<rect x="{cx - bw/2:.1f}" y="{y3:.1f}" width="{bw:.1f}" height="{h3:.1f}" fill="#00cec9"/>')
        parts.append(f'<text x="{cx:.1f}" y="{T + ph + 20}" text-anchor="middle" font-size="11" fill="#334155">{row["label"]}</text>')

        ay = T + ph - (row["avg_ast_depth"] / max_ast) * ph
        line_pts.append((cx, ay, row["avg_ast_depth"]))

    if len(line_pts) >= 2:
        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in line_pts)
        parts.append(f'<polyline fill="none" stroke="#1e293b" stroke-width="2.5" points="{pts_str}"/>')

    for x, y, val in line_pts:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#1e293b"/>')
        parts.append(f'<text x="{x:.1f}" y="{y - 9:.1f}" text-anchor="middle" font-size="10" font-weight="700" fill="#1e293b">{val:.1f}</text>')

    parts.append(f'<rect x="{L}" y="{H-26}" width="13" height="13" fill="#ff7675"/><text x="{L+18}" y="{H-15}" font-size="11.5" fill="#334155">1★ (Ранг B)</text>')
    parts.append(f'<rect x="{L+115}" y="{H-26}" width="13" height="13" fill="#fdcb6e"/><text x="{L+133}" y="{H-15}" font-size="11.5" fill="#334155">2★ (Ранг A)</text>')
    parts.append(f'<rect x="{L+230}" y="{H-26}" width="13" height="13" fill="#00cec9"/><text x="{L+248}" y="{H-15}" font-size="11.5" fill="#334155">3★ (Ранг S)</text>')
    parts.append(f'<circle cx="{L+360}" cy="{H-19}" r="4.5" fill="#1e293b"/><text x="{L+372}" y="{H-15}" font-size="11.5" fill="#334155">Глубина AST</text>')

    return _svg_wrap(W, H, "".join(parts))


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def build_reports(metrics: dict, out_dir: Path) -> None:
    """Сохраняет 4 векторных графика SVG, единый HTML-дашборд и 3 CSV-таблицы."""
    out_dir.mkdir(parents=True, exist_ok=True)

    svg1 = render_funnel_svg(metrics["funnel"])
    svg2 = render_errors_svg(metrics["top_errors"])
    svg3 = render_hints_svg(metrics["hints"], metrics["recovery_rate"])
    svg4 = render_quality_svg(metrics["quality"])

    (out_dir / "chart_1_funnel.svg").write_text(svg1, encoding="utf-8")
    (out_dir / "chart_2_top_errors.svg").write_text(svg2, encoding="utf-8")
    (out_dir / "chart_3_hint_impact.svg").write_text(svg3, encoding="utf-8")
    (out_dir / "chart_4_ast_quality.svg").write_text(svg4, encoding="utf-8")

    dashboard_html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <title>KERNEL // BREACH — Аналитический отчёт для курсовой</title>
  <style>
    body {{
      font-family: "Segoe UI", Arial, sans-serif;
      background: #f1f5f9;
      color: #0f172a;
      margin: 0;
      padding: 24px;
    }}
    .wrap {{ max-width: 1580px; margin: 0 auto; }}
    .head {{
      background: #0f172a;
      color: #f8fafc;
      padding: 20px 28px;
      border-radius: 12px;
      margin-bottom: 20px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
    }}
    .head h1 {{ margin: 0; font-size: 20px; letter-spacing: 0.5px; }}
    .kpi {{ display: flex; gap: 18px; font-size: 14px; color: #38bdf8; font-weight: 700; }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(720px, 1fr));
      gap: 18px;
    }}
    .card {{
      background: #ffffff;
      border: 1px solid #cbd5e1;
      border-radius: 12px;
      padding: 12px;
      box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
    }}
    .card svg {{ width: 100%; height: auto; display: block; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="head">
      <h1>KERNEL // BREACH — Исследование обучения и адаптивных подсказок</h1>
      <div class="kpi">
        <span>Тестировщиков: {metrics['unique_sessions']}</span>
        <span>Запусков кода: {metrics['total_runs']}</span>
        <span>Recovery Rate: {metrics['recovery_rate']}%</span>
      </div>
    </div>
    <div class="grid">
      <div class="card">{svg1}</div>
      <div class="card">{svg2}</div>
      <div class="card">{svg3}</div>
      <div class="card">{svg4}</div>
    </div>
  </div>
</body>
</html>
"""
    (out_dir / "dashboard_all.html").write_text(dashboard_html, encoding="utf-8")

    _write_csv(out_dir / "summary_funnel.csv", metrics["funnel"])
    _write_csv(out_dir / "summary_hints.csv", metrics["hints"])
    _write_csv(out_dir / "summary_ast_quality.csv", metrics["quality"])


def print_defense_report(metrics: dict) -> None:
    hints_map = {h["tier"]: h for h in metrics["hints"]}
    t0_win, t1_win, t2_win = hints_map[0]["win_next_pct"], hints_map[1]["win_next_pct"], hints_map[2]["win_next_pct"]
    t0_fix, t1_fix, t2_fix = hints_map[0]["fix_error_pct"], hints_map[1]["fix_error_pct"], hints_map[2]["fix_error_pct"]
    worst_lvl = max(metrics["funnel"], key=lambda r: r["dropoff_rate"])

    print("\n================ ВЫЖИМКА ДЛЯ ЗАЩИТЫ КУРСОВОЙ ================")
    print(f"Всего запусков кода: {metrics['total_runs']} | Уникальных тестировщиков: {metrics['unique_sessions']}")
    print(f"Главная точка отвала: {worst_lvl['label']} (отвал {worst_lvl['dropoff_rate']}%)")
    print(f"Победа на след. попытке: до подсказки {t0_win}% -> Ур.1 {t1_win}% -> Ур.2 {t2_win}%")
    print(f"Исправление той же ошибки: до подсказки {t0_fix}% -> Ур.1 {t1_fix}% -> Ур.2 {t2_fix}%")
    print(f"Общий Recovery Rate: {metrics['recovery_rate']}%")
    print("Дашборд (dashboard_all.html), 4 SVG-графика и CSV-таблицы сохранены в ./charts/")
    print("=============================================================\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Аналитика телеметрии KERNEL: BREACH")
    parser.add_argument("--input", type=Path, default=DEFAULT_LOG, help="Путь к telemetry_log.jsonl")
    parser.add_argument("--demo", action="store_true", help="Сгенерировать тестовый лог из 50 сессий и построить графики")
    args = parser.parse_args()

    log_path = args.input
    if args.demo:
        generate_demo_log(DEMO_LOG, n_sessions=50)
        log_path = DEMO_LOG
        print(f"[DEMO] Сгенерирован синтетический датасет: {log_path}")

    records = load_and_clean(log_path)
    metrics = compute_metrics(records)
    build_reports(metrics, OUT_DIR)
    print_defense_report(metrics)


if __name__ == "__main__":
    main()
