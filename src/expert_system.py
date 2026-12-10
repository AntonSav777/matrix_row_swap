"""Экспертная система выбора действия со строками матрицы."""

import json
import os

from src.processing_module import swap_extreme_rows


# В каждом правиле заданы номер, условие, рекомендация и объяснение.
RULES = (
    ("R1", "empty", "Введите непустую матрицу.",
     "На входе нет непустого списка строк."),
    ("R2", "wrong_shape", "Введите строки одинаковой ненулевой длины.",
     "Матрица должна быть прямоугольной, без пустых строк."),
    ("R3", "wrong_values", "Замените недопустимые элементы конечными числами.",
     "В матрице обнаружен элемент, который нельзя обработать как конечное число."),
    ("R4", "one_row", "Оставьте матрицу без изменений.",
     "Матрица содержит одну строку, переставить её не с чем."),
    ("R5", "equal_values", "Оставьте матрицу без изменений.",
     "Минимальный и максимальный элементы равны, поэтому все элементы одинаковы."),
    ("R6", "same_row", "Оставьте матрицу без изменений.",
     "Первый минимум и первый максимум расположены в одной строке."),
    ("R7", "different_rows", "Поменяйте местами строки с минимумом и максимумом.",
     "Первый минимум и первый максимум расположены в разных строках."),
)


def collect_facts(matrix):
    """Проверяет ввод и получает факты из результата модуля ЛР № 1–5."""
    if not isinstance(matrix, list) or not matrix:
        return {"empty": True}, None

    first_row = matrix[0]
    if not isinstance(first_row, list) or not first_row or any(
        not isinstance(row, list) or len(row) != len(first_row) for row in matrix
    ):
        return {"wrong_shape": True}, None

    # Тот же модуль проверяет конечность чисел и находит экстремумы.
    try:
        result = swap_extreme_rows(matrix)
    except ValueError:
        return {"wrong_values": True}, None

    facts = {
        "one_row": len(matrix) == 1,
        "equal_values": result["min_value"] == result["max_value"],
        "same_row": result["min_row"] == result["max_row"],
        "different_rows": result["min_row"] != result["max_row"],
    }
    return facts, result


def analyze(matrix):
    """Возвращает первое подходящее правило и результат обработки."""
    facts, result = collect_facts(matrix)
    for rule in RULES:
        if facts.get(rule[1]):
            return rule, result
    raise ValueError("Для этой матрицы не найдено подходящее правило.")


def show_result(matrix):
    (rule_id, _, advice, reason), result = analyze(matrix)
    print("Рекомендация:", advice)
    print(f"Сработало правило {rule_id}: {reason}")
    if result is not None:
        print(f'Минимум: {result["min_value"]}, строка {result["min_row"] + 1}')
        print(f'Максимум: {result["max_value"]}, строка {result["max_row"] + 1}')
        print("Результат:", result["matrix"])


def show_saved_operation(operation_id):
    """Передаёт сохранённую исходную матрицу из PostgreSQL в экспертную систему."""
    if not os.environ.get("MATRIX_DATABASE_URL"):
        raise ValueError("Задайте MATRIX_DATABASE_URL для базы ЛР № 5.")

    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.orm import Session

    from src.matrix_database import database_engine, find_operation

    engine = None
    try:
        engine = database_engine()
        with Session(engine) as session:
            operation = find_operation(session, operation_id)
            if operation is None:
                raise ValueError(f"Операция № {operation_id} не найдена.")
            matrix = operation.matrix.as_grid()
            print(f"Операция № {operation.id} из PostgreSQL: {operation.title}")
            print("Исходная матрица:", matrix)
    except SQLAlchemyError as error:
        raise ValueError(
            "Не удалось прочитать PostgreSQL. Проверьте подключение к ЛР № 5."
        ) from error
    finally:
        if engine is not None:
            engine.dispose()

    show_result(matrix)


def main():
    print("Экспертная система перестановки строк матрицы")
    print("1 — ввести матрицу")
    print("2 — прочитать операцию из PostgreSQL")
    print("0 — выйти")
    while True:
        try:
            action = input("\nВыберите действие: ").strip()
            if action == "0":
                break
            if action == "1":
                matrix = json.loads(input("Матрица в JSON, например [[1,2],[3,4]]: "))
                show_result(matrix)
            elif action == "2":
                show_saved_operation(int(input("Номер операции: ")))
            else:
                print("Доступные действия: 1, 2, 0.")
        except json.JSONDecodeError:
            print("Ошибка: проверьте скобки и запятые в матрице.")
        except ValueError as error:
            print("Ошибка:", error)
        except ModuleNotFoundError:
            print("Для PostgreSQL установите зависимости из requirements-lr5.txt.")
        except (EOFError, KeyboardInterrupt):
            break


if __name__ == "__main__":
    main()
