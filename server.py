import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from engine import run_level
from hint_engine import AdaptiveHintEngine

BASE_DIR = Path(__file__).resolve().parent
LEVELS_PATH = BASE_DIR / "levels.json"
TELEMETRY_PATH = BASE_DIR / "telemetry_log.jsonl"
STATIC_DIR = BASE_DIR / "static"

LEVELS: dict = json.loads(LEVELS_PATH.read_text(encoding="utf-8"))
HINT_ENGINE = AdaptiveHintEngine()

LEVEL_META: dict[str, dict] = {
    "1": {
        "brief": "Станция обесточена, к реактору ползёт жук. Подай питание 100 и выстрели.",
        "api": "drone.activate(power) | drone.fire()",
        "starter_code": (
            "power = 0  # ОШИБКА: нет питания! Поставь 100\n"
            "drone.activate(power)\n"
            "# Допиши команду выстрела: drone.fire()\n"
        ),
        "demo_code": (
            "power = 100\n"
            "drone.activate(power)\n"
            "drone.fire()\n"
        ),
    },
    "2": {
        "brief": "На шлюз летят 6 жуков. Уничтожь всех. Цикл for активирует режим OVERCLOCK (3★).",
        "api": "for i in range(6): | drone.fire()",
        "starter_code": (
            "# Пройди через цикл for ради 3 звёзд и режима OVERCLOCK:\n"
            "drone.fire()\n"
        ),
        "demo_code": (
            "for i in range(6):\n"
            "    drone.fire()\n"
        ),
    },
    "3": {
        "brief": "В волне враги ('enemy') и энергокапсулы ('energy'). Врагов сбивай, капсулы собирай.",
        "api": "scanner.scan_wave() | obj.type | drone.fire(obj) | drone.collect(obj)",
        "starter_code": (
            "for obj in scanner.scan_wave():\n"
            "    # Проверь obj.type через if / else:\n"
            "    drone.fire(obj)\n"
        ),
        "demo_code": (
            "for obj in scanner.scan_wave():\n"
            "    if obj.type == \"enemy\":\n"
            "        drone.fire(obj)\n"
            "    else:\n"
            "        drone.collect(obj)\n"
        ),
    },
    "4": {
        "brief": "Босс-Джаггернаут со случайным щитом (4–9 слоёв). Сними щит ЭМИ и добей рельсотроном.",
        "api": "boss.shield | drone.emp_blast(boss) | drone.railgun(boss)",
        "starter_code": (
            "# Сними все слои щита через while boss.shield > 0:\n"
            "# Затем добей босса командой drone.railgun(boss)\n"
            "drone.emp_blast(boss)\n"
        ),
        "demo_code": (
            "while boss.shield > 0:\n"
            "    drone.emp_blast(boss)\n"
            "\n"
            "drone.railgun(boss)\n"
        ),
    },
    "5": {
        "brief": "Осада шлюза! Следи за энергией дрона (< 20 -> recharge), бей swarmer, танки и собирай капсулы.",
        "api": "drone.energy | drone.recharge() | target.type ('swarmer'/'tank'/'energy') | target.shield",
        "starter_code": (
            "for target in scanner.scan_wave():\n"
            "    if drone.energy < 20:\n"
            "        drone.recharge()\n"
            "    # Обработай swarmer, tank (щит + выстрел) и energy:\n"
            "    if target.type == \"swarmer\":\n"
            "        drone.fire(target)\n"
        ),
        "demo_code": (
            "for target in scanner.scan_wave():\n"
            "    if drone.energy < 20:\n"
            "        drone.recharge()\n"
            "\n"
            "    if target.type == \"swarmer\":\n"
            "        drone.fire(target)\n"
            "    elif target.type == \"tank\":\n"
            "        while target.shield > 0:\n"
            "            drone.emp_blast(target)\n"
            "        drone.fire(target)\n"
            "    else:\n"
            "        drone.collect(target)\n"
        ),
    },
    "6": {
        "brief": "В эфире ложные голограммы ('decoy') — не стреляй в них! Отфильтруй врагов в список и дай залп.",
        "api": "[x for x in scanner.scan_wave() if ...] | drone.salvo(targets)",
        "starter_code": (
            "# Отфильтруй только врагов (type == 'enemy') генератором списка:\n"
            "targets = scanner.scan_wave()\n"
            "drone.salvo(targets)\n"
        ),
        "demo_code": (
            "targets = [obj for obj in scanner.scan_wave() if obj.type == \"enemy\"]\n"
            "drone.salvo(targets)\n"
        ),
    },
    "7": {
        "brief": "У каждой цели свой приоритет (P1–P5). Сбивай строго от большего к меньшему, иначе прорыв!",
        "api": "sorted(wave, key=lambda t: t.priority, reverse=True) | drone.fire(t)",
        "starter_code": (
            "wave = scanner.scan_wave()\n"
            "# Отсортируй wave по убыванию t.priority:\n"
            "for target in wave:\n"
            "    drone.fire(target)\n"
        ),
        "demo_code": (
            "wave = scanner.scan_wave()\n"
            "ordered = sorted(wave, key=lambda t: t.priority, reverse=True)\n"
            "for target in ordered:\n"
            "    drone.fire(target)\n"
        ),
    },
    "8": {
        "brief": "У врагов спецброня: ice->thermal, metal->acid, bio->cryo, plasma->emp. Используй словарь dict!",
        "api": "t.armor | drone.strike(t, weapon)",
        "starter_code": (
            "counters = {\n"
            "    \"ice\": \"thermal\",\n"
            "    # Допиши metal, bio и plasma\n"
            "}\n"
            "for t in scanner.scan_wave():\n"
            "    drone.strike(t, counters[t.armor])\n"
        ),
        "demo_code": (
            "counters = {\n"
            "    \"ice\": \"thermal\",\n"
            "    \"metal\": \"acid\",\n"
            "    \"bio\": \"cryo\",\n"
            "    \"plasma\": \"emp\"\n"
            "}\n"
            "for t in scanner.scan_wave():\n"
            "    drone.strike(t, counters[t.armor])\n"
        ),
    },
    "9": {
        "brief": "Управление роем из 3 дронов! У каждого своя роль: striker (огонь), emp (щиты), collector (капсулы).",
        "api": "swarm['striker'].fire(t) | swarm['emp'].emp_blast(t) | swarm['collector'].collect(t)",
        "starter_code": (
            "for t in scanner.scan_wave():\n"
            "    if t.type == \"energy\":\n"
            "        swarm[\"collector\"].collect(t)\n"
            "    # Распредели танки и рой между swarm['emp'] и swarm['striker']:\n"
            "    else:\n"
            "        swarm[\"striker\"].fire(t)\n"
        ),
        "demo_code": (
            "for t in scanner.scan_wave():\n"
            "    if t.type == \"energy\":\n"
            "        swarm[\"collector\"].collect(t)\n"
            "    elif t.type == \"tank\":\n"
            "        while t.shield > 0:\n"
            "            swarm[\"emp\"].emp_blast(t)\n"
            "        swarm[\"striker\"].fire(t)\n"
            "    else:\n"
            "        swarm[\"striker\"].fire(t)\n"
        ),
    },
    "10": {
        "brief": "ФИНАЛ СЕКТОРА 2: избегай decoy, собери капсулу, отсортируй угрозы по priority, сбей щиты и ударь по броне!",
        "api": "swarm['striker'].strike(t, w) | swarm['emp'].emp_blast(t) | swarm['collector'].collect(t)",
        "starter_code": (
            "counters = {\"ice\": \"thermal\", \"metal\": \"acid\", \"bio\": \"cryo\", \"plasma\": \"emp\"}\n"
            "wave = scanner.scan_wave()\n"
            "# 1. Собери капсулы через swarm['collector']\n"
            "# 2. Отфильтруй врагов (без energy и decoy) и отсортируй по priority\n"
            "# 3. Сними щиты через swarm['emp'] и добей через swarm['striker'].strike(...)\n"
        ),
        "demo_code": (
            "counters = {\"ice\": \"thermal\", \"metal\": \"acid\", \"bio\": \"cryo\", \"plasma\": \"emp\"}\n"
            "wave = scanner.scan_wave()\n"
            "\n"
            "for c in [x for x in wave if x.type == \"energy\"]:\n"
            "    swarm[\"collector\"].collect(c)\n"
            "\n"
            "enemies = [x for x in wave if x.type not in (\"energy\", \"decoy\")]\n"
            "for t in sorted(enemies, key=lambda x: x.priority, reverse=True):\n"
            "    while t.shield > 0:\n"
            "        swarm[\"emp\"].emp_blast(t)\n"
            "    swarm[\"striker\"].strike(t, counters[t.armor])\n"
        ),
    },
}

app = FastAPI(title="KERNEL: BREACH API")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class RunRequest(BaseModel):
    level_id: str
    code: str
    session_id: str = "anon"


def _save_telemetry(record: dict) -> None:
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(),
        **record,
    }
    with TELEMETRY_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/levels")
def list_levels():
    result = []
    for key, cfg in LEVELS.items():
        meta = LEVEL_META.get(key, {})
        result.append({
            **cfg,
            "brief": meta.get("brief", ""),
            "api": meta.get("api", ""),
            "starter_code": meta.get("starter_code", ""),
            "demo_code": meta.get("demo_code", ""),
        })
    return result


@app.post("/api/run")
def execute_code(req: RunRequest):
    level_cfg = LEVELS.get(str(req.level_id))
    if not level_cfg:
        raise HTTPException(status_code=404, detail="Уровень не найден")

    result = run_level(level_cfg, req.code)

    adaptive = HINT_ENGINE.evaluate(req.session_id, str(req.level_id), req.code, result)
    result["hint"] = adaptive["hint"]

    if "telemetry" in result:
        enriched_telemetry = {
            "session_id": req.session_id,
            **result["telemetry"],
            **adaptive["meta"],
        }
        result["telemetry"] = enriched_telemetry
        _save_telemetry(enriched_telemetry)

    return result
