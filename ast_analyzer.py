import ast
from dataclasses import dataclass, field


FORBIDDEN_CALLS = {
    "eval", "exec", "compile", "open", "__import__",
    "getattr", "setattr", "delattr", "globals", "locals", "vars", "input"
}

CONSTRUCT_HINTS = {
    "For": "цикл for (включает режим Overclock)",
    "While": "цикл while (защита от случайного щита)",
    "If": "условие if/else (авто-распознавание целей)",
    "FunctionDef": "собственную функцию def",
    "ListComp": "генератор списка [x for x in ...]",
    "Lambda": "сортировку с key=lambda ...",
    "Dict": "словарь {ключ: значение} для подбора оружия",
}


@dataclass
class AnalysisReport:
    is_safe: bool
    security_error: str | None = None
    syntax_error: str | None = None
    found_constructs: set[str] = field(default_factory=set)
    effective_lines: int = 0
    ast_depth: int = 0


def _compute_ast_depth(node: ast.AST, current: int = 0) -> int:
    children = list(ast.iter_child_nodes(node))
    if not children:
        return current
    return max(_compute_ast_depth(child, current + 1) for child in children)


def _count_effective_lines(code: str) -> int:
    lines = [
        line.strip()
        for line in code.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    return len(lines)


def analyze_code(code: str) -> AnalysisReport:
    """Разбирает AST до запуска: проверяет безопасность и собирает метрики."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return AnalysisReport(
            is_safe=False,
            syntax_error=f"Синтаксическая ошибка в строке {exc.lineno}: {exc.msg}"
        )

    found_constructs: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return AnalysisReport(
                is_safe=False,
                security_error="Импорт модулей запрещён протоколом станции."
            )

        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            return AnalysisReport(
                is_safe=False,
                security_error=f"Доступ к системному атрибуту '{node.attr}' заблокирован."
            )

        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_CALLS:
                return AnalysisReport(
                    is_safe=False,
                    security_error=f"Вызов '{node.func.id}()' запрещён в боевой консоли."
                )

        node_name = type(node).__name__
        if node_name in {"For", "While", "If", "FunctionDef", "ListComp", "Lambda", "Dict", "Try"}:
            found_constructs.add(node_name)

    return AnalysisReport(
        is_safe=True,
        found_constructs=found_constructs,
        effective_lines=_count_effective_lines(code),
        ast_depth=_compute_ast_depth(tree),
    )


def grade_solution(report: AnalysisReport, level_cfg: dict, won: bool) -> dict:
    """Выставляет 0-3 звезды, ранг и даёт человеческую подсказку."""
    if not won:
        return {
            "stars": 0,
            "rank": "F",
            "overclock_fx": False,
            "feedback": ["Миссия провалена. Исправь логику и перезапусти скрипт."]
        }

    grading = level_cfg.get("grading", {})
    required = set(grading.get("required_ast", []))
    max_lines = grading.get("max_lines_for_3_stars", 99)

    missing = required - report.found_constructs
    feedback: list[str] = []

    if missing:
        stars = 1
        rank = "B"
        overclock_fx = False
        missing_text = ", ".join(CONSTRUCT_HINTS.get(c, c) for c in sorted(missing))
        feedback.append(
            f"Цель выполнена вручную! Для 3 звёзд и режима Overclock используй: {missing_text}."
        )
    elif report.effective_lines <= max_lines:
        stars = 3
        rank = "S"
        overclock_fx = True
        feedback.append("Идеальный алгоритм! Режим OVERCLOCK активирован.")
    else:
        stars = 2
        rank = "A"
        overclock_fx = False
        feedback.append(
            f"Хорошая логика, но код можно сократить до {max_lines} строк "
            f"(сейчас: {report.effective_lines}) ради ранга S."
        )

    return {
        "stars": stars,
        "rank": rank,
        "overclock_fx": overclock_fx,
        "feedback": feedback,
    }
