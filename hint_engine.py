import re
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class SessionTracker:
    total_fails: int = 0
    error_counts: dict[str, int] = field(default_factory=lambda: defaultdict(int))


EVENT_TO_SIGNATURE: dict[str, str] = {
    "error_no_power": "no_power",
    "wrong_role": "wrong_role",
    "decoy_trap": "decoy_trap",
    "friendly_fire": "friendly_fire",
    "priority_breach": "priority_breach",
    "misfire": "low_energy",
    "wrong_weapon": "wrong_weapon",
    "ricochet": "shield_ricochet",
}

HINT_CATALOG: dict[str, dict[int, dict[str, str]]] = {
    "syntax_missing_colon": {
        1: {
            "title": "Пропущено двоеточие",
            "text": "В Python заголовки циклов и условий (for, while, if, else) всегда заканчиваются двоеточием.",
        },
        2: {
            "title": "Проверь конец строки",
            "text": "Поставь символ ':' в самом конце строки {line} — после него на новой строке нужен отступ в 4 пробела.",
        },
    },
    "syntax_assign_in_cond": {
        1: {
            "title": "Путаница между = и ==",
            "text": "Один знак '=' записывает значение в переменную, а для сравнения в условии нужен двойной знак.",
        },
        2: {
            "title": "Скелет сравнения",
            "text": "В строке {line} замени одиночное '=' на '=='. Например: if ___ == ___:",
        },
    },
    "syntax_indent": {
        1: {
            "title": "Ошибка отступов",
            "text": "Python понимает, какие команды находятся внутри цикла или if, только по отступам слева.",
        },
        2: {
            "title": "Как выровнять блок",
            "text": "Нажми Tab (4 пробела) перед командами внутри блока после строки с двоеточием ':' (район строки {line}).",
        },
    },
    "syntax_generic": {
        1: {
            "title": "Синтаксическая ошибка",
            "text": "Интерпретатор споткнулся о запись в строке {line}. Проверь скобки, кавычки и двоеточия.",
        },
        2: {
            "title": "Подсказка по проверке",
            "text": "Перечитай строку {line} и строку выше: все ли открытые скобки '(', '[' и кавычки '\"' закрыты?",
        },
    },
    "infinite_loop": {
        1: {
            "title": "Дрон перегрелся в бесконечном цикле",
            "text": "Условие твоего цикла while никогда не становится ложным — дрон повторяет команду до перегрева.",
        },
        2: {
            "title": "Условие выхода из while",
            "text": "Привяжи цикл к параметру, который уменьшается на каждом шаге: while ___ > 0: и внутри бей по щиту.",
        },
    },
    "name_error": {
        1: {
            "title": "Неизвестное имя в коде",
            "text": "Python не нашёл переменную или объект, который ты указал. Проверь точность написания и регистр букв.",
        },
        2: {
            "title": "Сверься с API-панелью",
            "text": "Доступные объекты написаны в синей строке сверху редактора (drone, swarm, scanner, boss). Опечатка даже в 1 букву вызывает NameError.",
        },
    },
    "attribute_error": {
        1: {
            "title": "У объекта нет такой команды",
            "text": "Ты вызвал метод или свойство, которого нет у этого объекта.",
        },
        2: {
            "title": "Подсказка по методам",
            "text": "Посмотри точное название команды после точки в верхней строке API (например, emp_blast, а не emp).",
        },
    },
    "key_error": {
        1: {
            "title": "Ключ не найден в словаре (KeyError)",
            "text": "Скрипт запросил в словаре ключ {missing_key}, но его там нет. Проверь опечатки, кавычки и регистр букв.",
        },
        2: {
            "title": "Сверь все ключи словаря",
            "text": "Для роя swarm доступны ключи \"striker\", \"emp\", \"collector\"; для словаря брони нужны все 4 типа: \"ice\", \"metal\", \"bio\", \"plasma\".",
        },
    },
    "no_power": {
        1: {
            "title": "Нет питания на турели",
            "text": "Команда выстрела сработала вхолостую — на станцию всё ещё подаётся меньше 100 энергии.",
        },
        2: {
            "title": "Порядок команд",
            "text": "Сначала запиши нужное число в переменную power (power = ___), передай её в drone.activate(___), и только потом стреляй.",
        },
    },
    "friendly_fire": {
        1: {
            "title": "Дружественный огонь!",
            "text": "Дрон расстрелял синюю энергокапсулу вместо того, чтобы подобрать её.",
        },
        2: {
            "title": "Разделение целей",
            "text": "Перед выстрелом проверь свойство obj.type через if / else: если это враг — стреляй, иначе — вызывай collect(___).",
        },
    },
    "shield_ricochet": {
        1: {
            "title": "Лазер отскакивает от щита",
            "text": "Обычный выстрел, strike и рельсотрон не пробивают броню, пока у цели активен щит (shield > 0).",
        },
        2: {
            "title": "Снятие брони",
            "text": "Сначала сбей слои щита командой emp_blast(___) внутри цикла while, а добивай цель уже после него.",
        },
    },
    "low_energy": {
        1: {
            "title": "Дрон разрядился в бою",
            "text": "На этом уровне каждый выстрел и ЭМИ тратят энергию. Когда её меньше 20, оружие даёт осечку.",
        },
        2: {
            "title": "Авто-подзарядка",
            "text": "В начале каждой итерации цикла добавь проверку: if drone.energy < ___: и вызови метод подзарядки из API-панели.",
        },
    },
    "missed_capsule": {
        1: {
            "title": "Капсула упущена",
            "text": "Враги уничтожены, но реактор остался без синих энергокапсул.",
        },
        2: {
            "title": "Собери все объекты energy",
            "text": "Отбери цели с type == \"energy\" (через ветку else или фильтр списка) и передай их в collect(___).",
        },
    },
    "targets_left": {
        1: {
            "title": "Не все цели уничтожены",
            "text": "Скрипт завершился раньше, чем сектор был очищен. Посмотри, до всех ли целей дошёл твой цикл.",
        },
        2: {
            "title": "Проверь границы цикла",
            "text": "Если врагов несколько, перебери их через for ... in range(___) или scanner.scan_wave().",
        },
    },
    "targets_left_boss": {
        1: {
            "title": "Фиксированное число выстрелов не сработает",
            "text": "У Джаггернаута при каждом запуске случайная прочность щита (от 4 до 9 слоёв).",
        },
        2: {
            "title": "Нужен цикл с условием",
            "text": "Вместо for используй while boss.shield > ___: для ЭМИ, а после цикла добей босса рельсотроном.",
        },
    },
    "decoy_trap": {
        1: {
            "title": "Попадание в ловушку (DECOY)",
            "text": "Дрон атаковал ложную голограмму (type == \"decoy\") и подорвал защиту. Ловушки нужно полностью игнорировать.",
        },
        2: {
            "title": "Фильтрация списка целей",
            "text": "Отбери настоящих врагов до атаки через генератор списка: targets = [x for x in scanner.scan_wave() if x.type == ___].",
        },
    },
    "priority_breach": {
        1: {
            "title": "Нарушен протокол приоритетов",
            "text": "Атакована цель P{got}, пока на арене активна более опасная угроза P{expected}. Бить нужно строго от большего приоритета к меньшему.",
        },
        2: {
            "title": "Сортировка по убыванию",
            "text": "Отсортируй список врагов до цикла: sorted(enemies, key=lambda t: t.___, reverse=___).",
        },
    },
    "wrong_weapon": {
        1: {
            "title": "Оружие не пробивает спецброню",
            "text": "Выстрел типом '{weapon}' бесполезен против брони '{armor}'. Обычный fire() на такие цели тоже не действует.",
        },
        2: {
            "title": "Подбор оружия по словарю",
            "text": "Создай словарь counters = {{\"ice\": ___, \"metal\": ___, ...}} по брифингу и атакуй методом strike(t, counters[t.___]).",
        },
    },
    "wrong_role": {
        1: {
            "title": "Неверная роль дрона в рое",
            "text": "Дрон с ролью '{role}' не умеет выполнять команду {attempted}(). У каждого юнита в рое узкая специализация.",
        },
        2: {
            "title": "Распределение команд через swarm",
            "text": "Вызывай команды у правильного дрона из словаря: огонь и strike — swarm[\"striker\"], снятие щита — swarm[\"___\"], капсулы — swarm[\"___\"].",
        },
    },
}


class AdaptiveHintEngine:
    def __init__(self) -> None:
        self._sessions: dict[tuple[str, str], SessionTracker] = defaultdict(SessionTracker)

    def _detect_signature(self, level_id: str, code: str, result: dict) -> tuple[str | None, dict]:
        """Определяет точную причину провала из AST-ошибки, рантайма или событий арены."""
        if result.get("won"):
            return None, {}

        ctx: dict[str, str | int] = {"line": "?"}
        err_msg = result.get("error") or result.get("message") or ""
        telemetry = result.get("telemetry", {})
        error_type = telemetry.get("error_type")

        if error_type == "SyntaxError":
            match = re.search(r"строке\s+(\d+)", err_msg)
            line_num = int(match.group(1)) if match else None
            ctx["line"] = str(line_num or "?")

            if "indent" in err_msg.lower():
                return "syntax_indent", ctx

            if line_num:
                lines = code.splitlines()
                if 1 <= line_num <= len(lines):
                    src_line = lines[line_num - 1].split("#")[0].strip()
                    if re.match(r"^(if|elif|while)\b", src_line) and re.search(r"(?<![=!<>])=(?!=)", src_line):
                        return "syntax_assign_in_cond", ctx
                    if re.match(r"^(for|while|if|elif|else)\b", src_line) and not src_line.endswith(":"):
                        return "syntax_missing_colon", ctx

            return "syntax_generic", ctx

        if error_type == "InfiniteLoop":
            return "infinite_loop", ctx
        if error_type == "NameError":
            return "name_error", ctx
        if error_type == "AttributeError":
            return "attribute_error", ctx
        if error_type == "KeyError":
            key_match = re.search(r"KeyError:\s*(.+)$", err_msg)
            ctx["missing_key"] = key_match.group(1).strip() if key_match else "?"
            return "key_error", ctx

        for ev in result.get("events", []):
            action = ev.get("action")
            signature = EVENT_TO_SIGNATURE.get(action)
            if not signature:
                continue

            if signature == "priority_breach":
                ctx["got"] = ev.get("got", "?")
                ctx["expected"] = ev.get("expected", "?")
            elif signature == "wrong_weapon":
                ctx["armor"] = ev.get("armor", "?")
                ctx["weapon"] = ev.get("weapon", "laser")
            elif signature == "wrong_role":
                ctx["role"] = ev.get("role", "?")
                ctx["attempted"] = ev.get("attempted", "?")

            return signature, ctx

        if "не собрана" in err_msg:
            return "missed_capsule", ctx
        if "всё ещё активна" in err_msg:
            return ("targets_left_boss" if str(level_id) == "4" else "targets_left"), ctx

        return None, ctx

    def evaluate(self, session_id: str, level_id: str, code: str, result: dict) -> dict:
        """Обновляет счётчики сессии и решает, какую подсказку показать."""
        key = (session_id, str(level_id))
        tracker = self._sessions[key]

        if result.get("won"):
            attempts_before_win = tracker.total_fails + 1
            self._sessions.pop(key, None)
            return {
                "hint": None,
                "meta": {
                    "attempt_num": attempts_before_win,
                    "error_signature": None,
                    "hint_triggered": False,
                    "hint_tier": 0,
                },
            }

        tracker.total_fails += 1
        signature, ctx = self._detect_signature(str(level_id), code, result)

        if not signature or signature not in HINT_CATALOG:
            return {
                "hint": None,
                "meta": {
                    "attempt_num": tracker.total_fails,
                    "error_signature": signature,
                    "hint_triggered": False,
                    "hint_tier": 0,
                },
            }

        tracker.error_counts[signature] += 1
        repeat_count = tracker.error_counts[signature]

        tier = 0
        if repeat_count >= 3:
            tier = 2
        elif repeat_count == 2 or tracker.total_fails >= 2:
            tier = 1

        if tier == 0:
            return {
                "hint": None,
                "meta": {
                    "attempt_num": tracker.total_fails,
                    "error_signature": signature,
                    "hint_triggered": False,
                    "hint_tier": 0,
                },
            }

        template = HINT_CATALOG[signature][tier]
        hint_payload = {
            "signature": signature,
            "tier": tier,
            "repeat_count": repeat_count,
            "title": template["title"],
            "text": template["text"].format(**ctx),
        }

        return {
            "hint": hint_payload,
            "meta": {
                "attempt_num": tracker.total_fails,
                "error_signature": signature,
                "hint_triggered": True,
                "hint_tier": tier,
            },
        }
