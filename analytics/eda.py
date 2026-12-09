"""Reproduce the Medium Clean case study with the public analytical queries."""

import argparse
import os
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from analytics.core import Analytics, Scope
from analytics.funnels import FUNNELS
from analytics.reports import REPORTS, report_parameters


FULL = Scope(date(2024, 1, 1), date(2025, 12, 31), datetime(2026, 1, 1, tzinfo=timezone.utc))
COHORT = replace(FULL, end=date(2025, 9, 30))
FUNNEL = replace(FULL, end=date(2025, 11, 30))
LAST_QUARTER = replace(FULL, start=date(2025, 10, 1))


def fmt(value, digits=2):
    if value is None:
        return "—"
    if isinstance(value, (int, float, Decimal)):
        return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",")
    return str(value)


def pct(value):
    return "—" if value is None else fmt(value * 100) + "%"


def table(headers, rows):
    return "\n".join([
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(map(str, row)) + " |" for row in rows),
    ])


def result(conn, metric, scope=FULL, **options):
    return REPORTS[metric].run(conn, scope, **report_parameters(metric, **options))


def acquisition(conn):
    channels = result(conn, "channels", COHORT)
    ranked = sorted((row for row in channels if row["ltv_cac"] is not None),
                    key=lambda row: row["ltv_cac"], reverse=True)
    most_valuable = max(channels, key=lambda row: row["observed_ltv"] or Decimal(0))
    most_cash = max(channels, key=lambda row: row["net_cash"] or Decimal(0))
    return "\n\n".join([
        "## Каналы привлечения",
        "Регистрации с января 2024 по сентябрь 2025. Денежный горизонт — первые 90 суток пользователя, USD.",
        table(("Канал", "Регистрации", "Доля", "Акт. 7д", "Оплата 90д", "D7", "D30",
               "Расходы", "Цена регистрации", "CAC", "LTV", "LTV/CAC", "Чистые поступления"),
              ((r["channel"], fmt(r["registrations"], 0), pct(r["registration_share"]), pct(r["activation_d7"]),
                pct(r["paid_conversion"]), pct(r["retention_d7"]), pct(r["retention_d30"]),
                *(fmt(r[key]) for key in ("marketing_spend", "cost_per_registration", "cac", "observed_ltv",
                                          "ltv_cac", "net_cash"))) for r in channels)),
        f"Максимальный наблюдаемый LTV на регистрацию у **{most_valuable['channel']}** "
        f"({fmt(most_valuable['observed_ltv'])} USD). Максимальный объём чистых поступлений у "
        f"**{most_cash['channel']}** ({fmt(most_cash['net_cash'])} USD). По LTV/CAC среди каналов "
        f"с положительным CAC лидирует **{ranked[0]['channel']}** "
        f"({fmt(ranked[0]['ltv_cac'])}), далее **{ranked[1]['channel']}** "
        f"({fmt(ranked[1]['ltv_cac'])}). Для Direct с нулевым CAC отношение не определено. "
        "Горизонт ограничен 90 сутками. Отношение использует общий знаменатель квалифицированных "
        "плательщиков и равно чистым поступлениям / расходы. [Методология](financial_analytics.md).",
    ])


def funnels(conn):
    rows = []
    losses = []
    for name in FUNNELS:
        strict = result(conn, "funnel", FUNNEL, funnel=name)
        independent = result(conn, "funnel", FUNNEL, funnel=name, mode="independent")
        rows.append((name, " → ".join(fmt(r["users"], 0) for r in strict),
                     pct(strict[-1]["overall_conversion"]), pct(independent[-1]["overall_conversion"])))
        worst = max(strict[1:], key=lambda row: row["lost_users"])
        losses.append((name, strict[worst["step"] - 2]["stage"], worst["stage"],
                       fmt(worst["lost_users"], 0), pct(worst["loss_rate"])))
    return "\n\n".join([
        "## Воронки",
        "Вход с января 2024 по ноябрь 2025. У каждого участника полное окно в 168 часов.",
        table(("Воронка", "Пользователи по этапам, строго", "Строгая общая", "Последний этап независимо"), rows),
        table(("Воронка", "От этапа", "К этапу", "Крупнейшая потеря, чел.", "Потеря, %"), losses),
        "Строгая онбординговая воронка исключает пользователей, создавших проект в обход "
        "добровольных шагов. Независимый последний этап показывает, сколько дошло до цели после входа. "
        "Оплата в checkout связана с шагами по времени, поскольку отдельного идентификатора оформления нет.",
    ])


def retention(conn):
    cells = result(conn, "retention", COHORT, split="onboarding")
    horizons = (1, 7, 14, 30, 60, 90)
    cohorts = []
    curves = {}
    for segment in ("onboarded_d0", "not_onboarded_d0"):
        rates = []
        for day in horizons:
            selected = [r for r in cells if r["mature"] and r["segment"] == segment and r["period"] == day]
            rates.append(Decimal(sum(r["returned_users"] for r in selected)) / sum(r["cohort_size"] for r in selected))
        curves[segment] = rates
        users = sum(r["cohort_size"] for r in cells if r["segment"] == segment and r["period"] == 1 and r["mature"])
        cohorts.append((segment, fmt(users, 0), *map(pct, rates)))
    sample = []
    for unit, periods in (("week", (0, 1, 4, 12)), ("month", (0, 1, 3, 6))):
        matrix = result(conn, "retention", FULL, matrix=unit)
        for r in matrix:
            first = date(2024, 1, 1)
            if r["cohort"] == first and r["period"] in periods:
                sample.append((unit, r["period"], r["cohort_size"], r["returned_users"], pct(r["retention"])))
    return "\n\n".join([
        "## Когорты и удержание",
        table(("Группа D0", "Регистрации", *(f"D{d}" for d in horizons)), cohorts),
        "Взвешенная доля возвращавшихся рассчитана как сумма числителей зрелых месячных когорт, "
        "делённая на сумму знаменателей. Разница D30 между группами составляет "
        f"**{fmt(100 * (curves['onboarded_d0'][3] - curves['not_onboarded_d0'][3]))} п.п.** "
        "Это наблюдаемая связь. Группы могли различаться изначально.",
        "Пример недельной и месячной матриц для когорты с началом 1 января 2024.",
        table(("Зерно", "Период", "Размер", "Вернулись", "Retention"), sample),
    ])


def financials(conn):
    cash = result(conn, "cash")[0]
    mrr = result(conn, "mrr")
    activity = result(conn, "activity")[-1]
    assert all(row["reconciled"] for row in mrr)
    fields = ("new_mrr", "expansion_mrr", "contraction_mrr", "churned_mrr", "reactivation_mrr")
    components = [sum(r[key] for r in mrr) for key in fields]
    changes = [r["closing_mrr"] - r["opening_mrr"] for r in mrr]
    lowest = min(range(len(mrr)), key=changes.__getitem__)
    loss_word = "падение" if changes[lowest] < 0 else "прирост"
    return "\n\n".join([
        "## Активность и финансы",
        f"На 31 декабря 2025 DAU — {activity['dau']}, WAU — {activity['wau']}, "
        f"MAU — {activity['mau']}, DAU/MAU — {pct(activity['dau_mau'])}.",
        f"За два года валовые денежные поступления составили {fmt(cash['gross_cash'])} USD, "
        f"возвраты — {fmt(cash['refunds'])} USD, чистые поступления — **{fmt(cash['net_cash'])} USD**. "
        f"ARPU — {fmt(cash['arpu'])} USD, ARPPU — {fmt(cash['arppu'])} USD, "
        f"доля возвратов по сумме — {pct(cash['refund_rate'])}, "
        f"доля неуспешных попыток оплаты — {pct(cash['payment_failure_rate'])}.",
        f"Закрывающий MRR вырос с {fmt(mrr[0]['closing_mrr'])} USD в январе 2024 до "
        f"**{fmt(mrr[-1]['closing_mrr'])} USD** в декабре 2025 "
        f"(ARR {fmt(mrr[-1]['arr'])} USD). Наименьшее изменение — {loss_word} "
        f"{fmt(changes[lowest])} USD в {mrr[lowest]['period_start']:%Y-%m}.",
        "Вклады за весь период в USD. Новый MRR — " + fmt(components[0])
        + ", расширение — " + fmt(components[1]) + ", сокращение — " + fmt(components[2])
        + ", прекращение платного доступа — " + fmt(components[3]) + ", реактивации — "
        + fmt(components[4]) + ". Все месяцы сошлись с независимым снимком тарифных состояний.",
        table(("Месяц", "Начало", "New", "Expansion", "Contraction", "Churned", "Reactivation", "Конец"),
              ((f"{r['period_start']:%Y-%m}", fmt(r["opening_mrr"]), *(fmt(r[key]) for key in fields),
                fmt(r["closing_mrr"])) for r in mrr)),
    ])


def segments(conn):
    rows = result(conn, "segment-summary", COHORT)
    churn = result(conn, "churn", LAST_QUARTER)[0]
    rfm = result(conn, "rfm")
    by_name = {r["behavior"]: r for r in rows}
    return "\n\n".join([
        "## Риск и реактивация",
        "Сегменты зафиксированы на 30 сентября 2025. Исход — отсутствие активности в следующие 30 дней.",
        table(("Сегмент", "Пользователи", "Платные", "Нет активности 30д", "Доля"),
              ((r["behavior"], r["users"], r["paying_users"], r["no_activity_next_30"],
                pct(r["no_activity_rate_30"])) for r in rows)),
        f"У At Risk доля составила {pct(by_name['At Risk']['no_activity_rate_30'])}, "
        f"у Dormant Users — {pct(by_name['Dormant Users']['no_activity_rate_30'])}, "
        f"у Active Users — {pct(by_name['Active Users']['no_activity_rate_30'])}. "
        "Это наблюдение о последующем поведении, без причинной интерпретации.",
        f"За Q4 2025 поведенческий отток — {pct(churn['user_churn_rate'])} "
        f"({churn['churned_users']} из {churn['user_base']}), платный — {pct(churn['subscription_churn_rate'])} "
        f"({churn['churned_subscribers']} из {churn['paid_base']}), валовая потеря MRR стартовой базы — "
        f"{pct(churn['revenue_churn_rate'])}. Событий прекращения платного доступа — "
        f"{churn['paid_access_ends']}, реактивированных платящих — {churn['reactivated_subscribers']}. "
        f"RFM на конец периода охватывает {len(rfm)} пользователей с успешными списаниями USD.",
    ])


def execution_plans(conn):
    rows = []
    for name, query in REPORTS.items():
        scope = (COHORT if name in ("channels", "unit-economics", "segments", "segment-summary", "retention")
                 else FUNNEL if name == "funnel" else LAST_QUARTER if name == "churn" else FULL)
        plan = query.explain(conn, scope, **report_parameters(name))
        root = plan["Plan"]
        rows.append((name, root["Node Type"], root["Actual Rows"], fmt(plan["Execution Time"], 3),
                     root.get("Shared Hit Blocks", 0), root.get("Shared Read Blocks", 0),
                     root.get("Temp Written Blocks", 0)))
    return "\n\n".join([
        "## EXPLAIN ANALYZE",
        "Локальный прогон после `ANALYZE`. В таблице время на стороне PostgreSQL, "
        "без экспорта. Буферы указаны в блоках PostgreSQL, планы проверялись после основных расчётов.",
        table(("Запрос", "Корневой узел", "Строки", "мс", "Hits", "Reads", "Temp writes"), rows),
    ])


def late_comparison(database_url):
    if not database_url:
        return "## Поздние данные\n\nДля проверки на Small Dirty задайте `DIRTY_DATABASE_URL`."
    with Analytics(database_url).snapshot() as conn:
        impacts = result(conn, "late-impact", replace(FULL, as_of=datetime(2026, 1, 5, tzinfo=timezone.utc)))
        if not impacts:
            return "## Поздние данные\n\nВ указанной базе не зарегистрировано затронутых дней."
        impact = impacts[0]
        scope = replace(FULL, start=impact["event_day"], end=impact["mau_through"])
        new = replace(scope, as_of=datetime(2026, 1, 5, tzinfo=timezone.utc))
        before, after = result(conn, "activity", scope), result(conn, "activity", new)
        funnel_scope = replace(scope, start=impact["funnel_entrance_from"], end=impact["funnel_entrance_through"])
        old_steps = result(conn, "funnel", funnel_scope)
        new_steps = result(conn, "funnel", replace(funnel_scope, as_of=new.as_of))
    end_wau = (impact["wau_through"] - impact["event_day"]).days
    return "\n\n".join([
        "## Поздние данные",
        f"Отдельная база Small Dirty. Зарегистрировано {impact['logged_late_events']} позднее событие "
        f"за {impact['event_day']}. Потенциально затронуты WAU по {impact['wau_through']}, "
        f"MAU по {impact['mau_through']} и регистрационные когорты пользователей этого дня.",
        table(("Метрика", "До поступления", "После поступления"), (
            ("DAU в день события", before[0]["dau"], after[0]["dau"]),
            ("WAU в последний зависимый день", before[end_wau]["wau"], after[end_wau]["wau"]),
            ("MAU в последний зависимый день", before[-1]["mau"], after[-1]["mau"]),
            ("Онбординг завершён, строгая воронка", old_steps[2]["users"], new_steps[2]["users"]),
        )),
        "Зависимое окно требует проверки даже при неизменном результате. При добавлении события "
        "счётчик уникальных пользователей может остаться прежним, если есть другая активность. "
        "SQL-тест с независимой фикстурой подтверждает изменение DAU, WAU, MAU и Retention при таком поступлении.",
    ])


def main():
    parser = argparse.ArgumentParser(description="Write the reproducible Medium ProductPulse case study.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.error("Set DATABASE_URL to a Medium Clean PostgreSQL database.")
    with Analytics(url).snapshot() as connection:
        source = connection.execute("""SELECT src.fingerprint, src.manifest->'parameters'->>'seed' AS seed,
                                             current_setting('server_version') AS version
            FROM etl.sources src JOIN etl.runs r ON r.source_id = src.fingerprint
            WHERE r.status = 'succeeded' AND src.manifest->>'mode' = 'clean'
              AND src.manifest->'parameters'->>'size' = 'medium'
              AND src.manifest->'parameters'->>'start' = '2024-01-01'
              AND src.manifest->'parameters'->>'end' = '2025-12-31'
            ORDER BY r.id LIMIT 1""").fetchone()
        if source is None:
            parser.error("Load Medium Clean for 2024–2025 through the ETL first.")
        sections = [section(connection) for section in (acquisition, funnels, retention, financials, segments,
                                                         execution_plans)]
    header = (
        "# Анализ Medium Clean\n\nДанные синтетические и описывают моделируемый SaaS. "
        f"Период 2024–2025, UTC, срез 1 января 2026, seed {source['seed']}, PostgreSQL {source['version']}. "
        f"Отпечаток источника ETL — `{source['fingerprint']}`. "
        "Расчёты используют только загруженные факты.\n\n"
        "Воспроизведение из корня проекта с `DATABASE_URL` для Medium Clean. "
        "Для раздела о поздних событиях дополнительно задайте `DIRTY_DATABASE_URL` для Small Dirty.\n\n"
        "```powershell\npython -m analytics.eda --output docs/analysis_report.md\n```"
    )
    sections.append(late_comparison(os.environ.get("DIRTY_DATABASE_URL")))
    args.output.write_text("\n\n".join((header, *sections)) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
