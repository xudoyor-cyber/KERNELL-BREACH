import random
import sys
import time
from dataclasses import dataclass

from ast_analyzer import analyze_code, grade_solution

ARMOR_COUNTERS = {
    "ice": "thermal",
    "metal": "acid",
    "bio": "cryo",
    "plasma": "emp",
}

ROLE_PERMISSIONS = {
    "universal": {"activate", "recharge", "fire", "salvo", "strike", "emp_blast", "railgun", "collect"},
    "striker": {"activate", "recharge", "fire", "salvo", "strike", "railgun"},
    "emp": {"activate", "recharge", "emp_blast"},
    "collector": {"activate", "recharge", "collect"},
}


class OverheatError(Exception):
    """Игровая ошибка при бесконечном цикле или превышении лимита операций."""


@dataclass
class Target:
    id: str
    type: str
    hp: int = 1
    shield: int = 0
    priority: int = 1
    armor: str | None = None
    alive: bool = True
    collected: bool = False


class Arena:
    def __init__(self, level_cfg: dict):
        self.level_cfg = level_cfg
        self.energy_enabled: bool = level_cfg.get("energy_enabled", False)
        self.power_required: int = level_cfg.get("power_required", 100)
        self.enforce_order: str | None = level_cfg.get("enforce_order")
        self.priority_breached: bool = False
        self.events: list[dict] = []
        self.console: list[str] = []
        self.current_line: int = 0
        self.tick: int = 0
        self.combo: int = 0

        self.targets: list[Target] = []
        self.boss: Target | None = None

        for raw in level_cfg["entities"]:
            shield = raw.get("shield", 0)
            if "shield_range" in raw:
                lo, hi = raw["shield_range"]
                shield = random.randint(lo, hi)

            target = Target(
                id=raw["id"],
                type=raw["type"],
                hp=raw.get("hp", 1),
                shield=shield,
                priority=raw.get("priority", 1),
                armor=raw.get("armor"),
            )
            self.targets.append(target)
            if raw.get("is_boss"):
                self.boss = target

        drone_defs = level_cfg.get("drones") or [{"id": "UNIT-01", "role": "universal"}]
        init_power = level_cfg.get("initial_power", 100)
        self.drones: list[Drone] = [
            Drone(self, drone_id=d["id"], role=d["role"], initial_power=init_power)
            for d in drone_defs
        ]

    def log_event(self, action: str, **payload) -> None:
        self.tick += 1
        self.events.append({
            "tick": self.tick,
            "line": self.current_line,
            "action": action,
            **payload,
        })

    def next_active_target(self) -> Target | None:
        for t in self.targets:
            if t.alive and not t.collected:
                return t
        return None

    def check_priority(self, obj: Target, drone_id: str) -> bool:
        """Проверяет, что атакована угроза с максимальным текущим приоритетом."""
        if self.enforce_order != "priority_desc":
            return True
        if obj.type in ("energy", "decoy"):
            return True
        active_enemies = [t for t in self.targets if t.alive and t.type not in ("energy", "decoy")]
        if not active_enemies:
            return True
        max_prio = max(t.priority for t in active_enemies)
        if obj.priority < max_prio:
            self.priority_breached = True
            self.log_event(
                "priority_breach",
                drone_id=drone_id,
                target=obj.id,
                got=obj.priority,
                expected=max_prio,
                fx="screen_glitch",
            )
            return False
        return True

    def check_victory(self) -> tuple[bool, str]:
        if self.priority_breached:
            return False, "Нарушен протокол приоритетов! Более опасная цель прорвала оборону."

        for t in self.targets:
            if t.type == "energy":
                if not t.alive:
                    return False, f"Энергокапсула {t.id} уничтожена дружественным огнём!"
                if not t.collected:
                    return False, f"Энергокапсула {t.id} не собрана — щит реактора упал."
            elif t.type == "decoy":
                if not t.alive:
                    return False, f"Ложная цель {t.id} взорвала ловушку! Игнорируй объекты type == 'decoy'."
            else:
                if t.alive:
                    return False, f"Угроза {t.id} ({t.type}) всё ещё активна!"
        return True, "Сектор очищен!"


class Scanner:
    def __init__(self, arena: Arena):
        self._arena = arena

    def scan_wave(self) -> list[Target]:
        self._arena.log_event("scan_wave", drone_id=self._arena.drones[0].id, count=len(self._arena.targets))
        return list(self._arena.targets)


class Drone:
    def __init__(self, arena: Arena, drone_id: str = "UNIT-01", role: str = "universal", initial_power: int = 100):
        self._arena = arena
        self.id: str = drone_id
        self.role: str = role
        self.power: int = initial_power
        self.energy: int = 100

    def _can_perform(self, action_name: str) -> bool:
        allowed = ROLE_PERMISSIONS.get(self.role, set())
        if action_name not in allowed:
            self._arena.log_event("wrong_role", drone_id=self.id, role=self.role, attempted=action_name)
            return False
        return True

    def _consume_energy(self, cost: int, action_name: str) -> bool:
        if not self._arena.energy_enabled:
            return True
        if self.energy < cost:
            self._arena.log_event("misfire", drone_id=self.id, reason="low_energy", attempted=action_name)
            return False
        self.energy -= cost
        return True

    def activate(self, power: int) -> None:
        self.power = power
        fx = "station_neon_boot" if power >= self._arena.power_required else "dim_spark"
        self._arena.log_event("activate", drone_id=self.id, power=power, fx=fx)

    def recharge(self) -> None:
        self.energy = 100
        self._arena.log_event("recharge", drone_id=self.id, energy=self.energy, fx="lightning_surge")

    def fire(self, target: Target | None = None) -> None:
        if not self._can_perform("fire"):
            return
        if self.power < self._arena.power_required:
            self._arena.log_event("error_no_power", drone_id=self.id, power=self.power)
            return
        if not self._consume_energy(15, "fire"):
            return

        obj = target if target is not None else self._arena.next_active_target()
        if obj is None or not obj.alive:
            self._arena.log_event("fire_miss", drone_id=self.id)
            return

        if obj.type == "energy":
            obj.alive = False
            self._arena.combo = 0
            self._arena.log_event("friendly_fire", drone_id=self.id, target=obj.id, fx="screen_glitch")
            return

        if obj.type == "decoy":
            obj.alive = False
            self._arena.combo = 0
            self._arena.log_event("decoy_trap", drone_id=self.id, target=obj.id, fx="screen_glitch")
            return

        if not self._arena.check_priority(obj, self.id):
            return

        if obj.armor is not None:
            self._arena.log_event("wrong_weapon", drone_id=self.id, target=obj.id, armor=obj.armor, weapon="laser")
            return

        if obj.shield > 0:
            self._arena.log_event("ricochet", drone_id=self.id, target=obj.id, shield=obj.shield)
            return

        obj.hp -= 1
        if obj.hp <= 0:
            obj.alive = False
            self._arena.combo += 1
            self._arena.log_event(
                "destroy",
                drone_id=self.id,
                target=obj.id,
                combo=self._arena.combo,
                fx="neon_explosion",
            )

    def salvo(self, targets: list[Target]) -> None:
        """Залповый огонь по готовому списку целей (Уровень 6)."""
        if not self._can_perform("salvo"):
            return
        if not isinstance(targets, (list, tuple)):
            self._arena.log_event("salvo_error", drone_id=self.id)
            return
        for obj in targets:
            self.fire(obj)

    def strike(self, target: Target, weapon: str) -> None:
        """Точечный удар спец-частотой по бронированным целям (Уровни 8 и 10)."""
        if not self._can_perform("strike"):
            return
        if not self._consume_energy(15, "strike"):
            return
        if target is None or not target.alive:
            return

        if target.type == "energy":
            target.alive = False
            self._arena.log_event("friendly_fire", drone_id=self.id, target=target.id, fx="screen_glitch")
            return

        if target.type == "decoy":
            target.alive = False
            self._arena.log_event("decoy_trap", drone_id=self.id, target=target.id, fx="screen_glitch")
            return

        if not self._arena.check_priority(target, self.id):
            return

        if target.shield > 0:
            self._arena.log_event("ricochet", drone_id=self.id, target=target.id, shield=target.shield)
            return

        expected_weapon = ARMOR_COUNTERS.get(target.armor)
        if expected_weapon and weapon != expected_weapon:
            self._arena.log_event(
                "wrong_weapon",
                drone_id=self.id,
                target=target.id,
                armor=target.armor,
                weapon=weapon,
            )
            return

        target.hp = 0
        target.alive = False
        self._arena.combo += 1
        self._arena.log_event(
            "strike_kill",
            drone_id=self.id,
            target=target.id,
            weapon=weapon,
            combo=self._arena.combo,
            fx="slowmo_finish" if target == self._arena.boss else "neon_explosion",
        )

    def emp_blast(self, target: Target | None = None) -> None:
        if not self._can_perform("emp_blast"):
            return
        if not self._consume_energy(15, "emp_blast"):
            return

        obj = target if target is not None else self._arena.next_active_target()
        if obj is None or not obj.alive:
            return

        if not self._arena.check_priority(obj, self.id):
            return

        if obj.shield > 0:
            obj.shield -= 1
            fx = "shield_shatter_final" if obj.shield == 0 else "shield_crack"
            self._arena.log_event("emp_hit", drone_id=self.id, target=obj.id, shield_left=obj.shield, fx=fx)
        else:
            self._arena.log_event("emp_no_effect", drone_id=self.id, target=obj.id)

    def railgun(self, target: Target | None = None) -> None:
        if not self._can_perform("railgun"):
            return
        obj = target if target is not None else self._arena.next_active_target()
        if obj is None or not obj.alive:
            return

        if obj.shield > 0:
            self._arena.log_event("ricochet", drone_id=self.id, target=obj.id, shield=obj.shield)
            return

        obj.hp = 0
        obj.alive = False
        self._arena.log_event("railgun_kill", drone_id=self.id, target=obj.id, fx="slowmo_finish")

    def collect(self, target: Target) -> None:
        if not self._can_perform("collect"):
            return
        if target.type == "energy" and target.alive and not target.collected:
            target.collected = True
            self.energy = min(100, self.energy + 25)
            self._arena.log_event("collect", drone_id=self.id, target=target.id, fx="magnet_beam")
        else:
            self._arena.log_event("collect_failed", drone_id=self.id, target=target.id, fx="spark_error")


def run_level(level_cfg: dict, player_code: str) -> dict:
    """Главный вход: AST-проверка -> безопасный запуск -> оценка -> телеметрия."""
    started_at = time.perf_counter()
    report = analyze_code(player_code)

    if not report.is_safe:
        return {
            "status": "blocked",
            "won": False,
            "stars": 0,
            "rank": "F",
            "error": report.security_error or report.syntax_error,
            "events": [],
            "telemetry": {
                "level_id": level_cfg["id"],
                "error_type": "SyntaxError" if report.syntax_error else "SecurityViolation",
                "effective_lines": report.effective_lines,
                "ast_depth": report.ast_depth,
            },
        }

    arena = Arena(level_cfg)
    scanner = Scanner(arena)
    swarm_map = {d.role: d for d in arena.drones}

    safe_builtins = {
        "range": range,
        "len": len,
        "int": int,
        "float": float,
        "str": str,
        "bool": bool,
        "list": list,
        "dict": dict,
        "set": set,
        "tuple": tuple,
        "sorted": sorted,
        "reversed": reversed,
        "enumerate": enumerate,
        "zip": zip,
        "min": min,
        "max": max,
        "abs": abs,
        "sum": sum,
        "any": any,
        "all": all,
        "print": lambda *args: arena.console.append(" ".join(map(str, args))),
    }

    sandbox_globals = {
        "__builtins__": safe_builtins,
        "drone": arena.drones[0],
        "drones": arena.drones,
        "swarm": swarm_map,
        "scanner": scanner,
    }
    if arena.boss is not None:
        sandbox_globals["boss"] = arena.boss

    max_steps = level_cfg.get("max_steps", 200)
    executed_steps = 0
    runtime_error: str | None = None
    error_type: str | None = None

    def tracer(frame, event, arg):
        nonlocal executed_steps
        if frame.f_code.co_filename == "<player_code>" and event == "line":
            executed_steps += 1
            arena.current_line = frame.f_lineno
            if executed_steps > max_steps:
                arena.log_event("overheat", drone_id=arena.drones[0].id, fx="drone_smoke_alarm")
                raise OverheatError("ПЕРЕГРЕВ: Бесконечный цикл или слишком много шагов!")
        return tracer

    compiled = compile(player_code, "<player_code>", "exec")
    sys.settrace(tracer)
    try:
        exec(compiled, sandbox_globals, {})
    except OverheatError as exc:
        runtime_error = str(exc)
        error_type = "InfiniteLoop"
    except Exception as exc:
        runtime_error = f"{type(exc).__name__}: {exc}"
        error_type = type(exc).__name__
    finally:
        sys.settrace(None)

    won, status_msg = (False, runtime_error) if runtime_error else arena.check_victory()
    grade = grade_solution(report, level_cfg, won)
    elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)

    return {
        "status": "victory" if won else "failed",
        "message": status_msg,
        "won": won,
        "stars": grade["stars"],
        "rank": grade["rank"],
        "overclock_fx": grade["overclock_fx"],
        "feedback": grade["feedback"],
        "events": arena.events,
        "console": arena.console,
        "telemetry": {
            "level_id": level_cfg["id"],
            "won": won,
            "stars": grade["stars"],
            "effective_lines": report.effective_lines,
            "ast_depth": report.ast_depth,
            "constructs": sorted(report.found_constructs),
            "executed_steps": executed_steps,
            "error_type": error_type,
            "exec_ms": elapsed_ms,
        },
    }
