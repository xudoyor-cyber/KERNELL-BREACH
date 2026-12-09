import json
from pathlib import Path

from engine import run_level
from hint_engine import AdaptiveHintEngine

LEVELS = json.loads((Path(__file__).resolve().parent / "levels.json").read_text(encoding="utf-8"))

SOLUTIONS = {
    "1": "power = 100\ndrone.activate(power)\ndrone.fire()\n",
    "2": "for i in range(6):\n    drone.fire()\n",
    "3": (
        "for obj in scanner.scan_wave():\n"
        "    if obj.type == 'enemy':\n"
        "        drone.fire(obj)\n"
        "    else:\n"
        "        drone.collect(obj)\n"
    ),
    "4": "while boss.shield > 0:\n    drone.emp_blast(boss)\ndrone.railgun(boss)\n",
    "5": (
        "for target in scanner.scan_wave():\n"
        "    if drone.energy < 20:\n"
        "        drone.recharge()\n"
        "    if target.type == 'swarmer':\n"
        "        drone.fire(target)\n"
        "    elif target.type == 'tank':\n"
        "        while target.shield > 0:\n"
        "            drone.emp_blast(target)\n"
        "        drone.fire(target)\n"
        "    else:\n"
        "        drone.collect(target)\n"
    ),
    "6": "targets = [o for o in scanner.scan_wave() if o.type == 'enemy']\ndrone.salvo(targets)\n",
    "7": "for t in sorted(scanner.scan_wave(), key=lambda x: x.priority, reverse=True):\n    drone.fire(t)\n",
    "8": (
        "counters = {'ice': 'thermal', 'metal': 'acid', 'bio': 'cryo', 'plasma': 'emp'}\n"
        "for t in scanner.scan_wave():\n"
        "    drone.strike(t, counters[t.armor])\n"
    ),
    "9": (
        "for t in scanner.scan_wave():\n"
        "    if t.type == 'energy':\n"
        "        swarm['collector'].collect(t)\n"
        "    elif t.type == 'tank':\n"
        "        while t.shield > 0:\n"
        "            swarm['emp'].emp_blast(t)\n"
        "        swarm['striker'].fire(t)\n"
        "    else:\n"
        "        swarm['striker'].fire(t)\n"
    ),
    "10": (
        "counters = {'ice': 'thermal', 'metal': 'acid', 'bio': 'cryo', 'plasma': 'emp'}\n"
        "wave = scanner.scan_wave()\n"
        "for c in [x for x in wave if x.type == 'energy']:\n"
        "    swarm['collector'].collect(c)\n"
        "enemies = [x for x in wave if x.type not in ('energy', 'decoy')]\n"
        "for t in sorted(enemies, key=lambda x: x.priority, reverse=True):\n"
        "    while t.shield > 0:\n"
        "        swarm['emp'].emp_blast(t)\n"
        "    swarm['striker'].strike(t, counters[t.armor])\n"
    ),
}


def run_all_tests() -> None:
    # 1. Все 10 уровней проходят на 3 звезды (Ранг S)
    for lvl_id, code in SOLUTIONS.items():
        res = run_level(LEVELS[lvl_id], code)
        assert res["won"], f"Level {lvl_id} failed: {res}"
        assert res["stars"] == 3 and res["rank"] == "S", f"Level {lvl_id} expected 3 stars, got {res}"

    # 2. Защита песочницы AST
    for attack in ["import os", "drone.__class__.__bases__", "eval('1+1')", "open('x.txt')"]:
        res = run_level(LEVELS["1"], attack)
        assert res["status"] == "blocked", f"Attack not blocked: {attack}"

    # 3. Защита от бесконечного цикла
    res_loop = run_level(LEVELS["4"], "while True:\n    drone.emp_blast(boss)\n")
    assert not res_loop["won"] and res_loop["telemetry"]["error_type"] == "InfiniteLoop"

    # 4. Эскалация подсказок по новым ошибкам Сектора 2
    he = AdaptiveHintEngine()
    sector2_fails = [
        ("6", "drone.salvo(scanner.scan_wave())", "decoy_trap"),
        ("7", "for t in scanner.scan_wave():\n    drone.fire(t)", "priority_breach"),
        ("8", "for t in scanner.scan_wave():\n    drone.fire(t)", "wrong_weapon"),
        ("8", "c = {}\nfor t in scanner.scan_wave():\n    drone.strike(t, c[t.armor])", "key_error"),
        ("9", "for t in scanner.scan_wave():\n    swarm['collector'].fire(t)", "wrong_role"),
    ]
    for idx, (lvl_id, bad_code, expected_sig) in enumerate(sector2_fails):
        sess = f"test_sess_{idx}"
        tiers = []
        for _ in range(3):
            res = run_level(LEVELS[lvl_id], bad_code)
            out = he.evaluate(sess, lvl_id, bad_code, res)
            assert out["meta"]["error_signature"] == expected_sig, f"Expected {expected_sig}, got {out}"
            tiers.append(out["meta"]["hint_tier"])
        assert tiers == [0, 1, 2], f"Bad escalation for {expected_sig}: {tiers}"

    print("ALL 10 LEVELS + SECURITY SANDBOX + INFINITE LOOP + SECTOR 2 ADAPTIVE HINTS PASSED!")


if __name__ == "__main__":
    run_all_tests()
