import json

import pytest

from app.services.ai_service import AIConfig, AIProviderError, answer_question, extract_json, ungrounded_numbers
from app.services.data_quality_service import build_quality_report
from app.services.query_engine import QueryError, execute_plan, validate_plan
from app.services.question_parser import interpret_question
from app.tests.helpers import sales_typed


def run(question):
    df, types, _ = sales_typed()
    q = build_quality_report(df)
    return answer_question(df, types, question, q, AIConfig(), mode="deterministic")


def test_top_product_by_revenue_is_computed_not_invented():
    r = run("Qual produto apresentou maior faturamento?")
    assert r["status"] == "ok" and r["mode"] == "deterministic"
    assert r["plan"]["operation"] == "group_by" and r["plan"]["value2"] == "Quantidade"
    assert r["result"]["data"]["data"][0]["label"] == "Mouse"
    assert "Mouse" in r["answer"] and "399,20" in r["answer"]


def test_category_with_most_sales_quantity():
    r = run("Qual categoria possui maior quantidade de vendas?")
    assert r["plan"]["value"] == "Quantidade"
    assert r["result"]["data"]["data"][0]["label"] == "Papelaria"  # 10+4+20+6 = 40 vs 11


def test_average_price_plural_matching():
    r = run("Qual foi a média de preços?")
    assert r["plan"] == {**r["plan"], "operation": "aggregate", "aggregation": "mean"}
    assert r["result"]["data"]["result"] == pytest.approx((2.5 * 2 + 15.9 * 2 + 49.9 * 2 + 89 * 2) / 8)


def test_quality_question_and_row_count():
    assert run("Existem valores inconsistentes?")["plan"]["operation"] == "quality_summary"
    assert run("Quais informações merecem atenção?")["plan"]["operation"] == "quality_summary"
    r = run("Quantos registros existem?")
    assert "8 registro" in r["answer"]


def test_months_question_returns_timeseries():
    r = run("Quais foram os meses com maior movimentação?")
    assert r["plan"]["operation"] == "timeseries" and r["plan"]["freq"] == "M"
    assert r["result"]["data"]["highlights"]["max"]["label"] == "2024-03"


def test_unanswerable_does_not_invent():
    r = run("Qual a cor favorita do presidente?")
    assert r["status"] == "unanswerable" and r["plan"] is None and "Colunas disponíveis" in r["answer"]


def test_validate_plan_rejects_unsafe_plans():
    df, types, _ = sales_typed()
    for bad in [
        {"operation": "sql", "query": "DROP TABLE users"},
        {"operation": "group_by", "group_by": "Inexistente"},
        {"operation": "group_by", "group_by": "Produto", "aggregation": "exec"},
        {"operation": "aggregate", "value": "Preço; DROP"},
        {"operation": "group_by", "group_by": "Produto", "filters": [{"column": "Preço", "op": "regex", "value": "x"}]},
        "SELECT * FROM x",
    ]:
        with pytest.raises(QueryError):
            validate_plan(bad, df, types)


def test_filters_applied_before_calculation():
    df, types, _ = sales_typed()
    plan = validate_plan({"operation": "aggregate", "value": "Quantidade", "aggregation": "sum",
                          "filters": [{"column": "Categoria", "op": "eq", "value": "Informática"}]}, df, types)
    assert execute_plan(df, types, plan)["data"]["result"] == 11


class FakeProvider:
    def __init__(self, plan, explanation):
        self.plan, self.explanation, self.calls = plan, explanation, []

    def complete(self, system, user):
        self.calls.append(user)
        return json.dumps(self.plan) if len(self.calls) == 1 else self.explanation


def test_ai_flow_validates_plan_and_receives_only_schema():
    df, types, _ = sales_typed()
    prov = FakeProvider({"operation": "group_by", "group_by": "Categoria", "value": "Quantidade", "aggregation": "sum"},
                        "A categoria Papelaria lidera com 40 unidades.")
    r = answer_question(df, types, "Qual categoria vende mais?", None, AIConfig(provider="x", api_key="k", model="m"), "ai", prov)
    assert r["mode"] == "ai" and r["status"] == "ok" and r["answer"].startswith("A categoria Papelaria")
    assert r["warnings"] == []
    assert "Caneta" not in prov.calls[0] and "Quantidade" in prov.calls[0]  # nenhuma linha de dados no plano


def test_ai_invented_numbers_are_flagged_and_replaced():
    df, types, _ = sales_typed()
    prov = FakeProvider({"operation": "group_by", "group_by": "Categoria", "value": "Quantidade", "aggregation": "sum"},
                        "Papelaria vendeu 9.999 unidades.")
    r = answer_question(df, types, "Qual categoria vende mais?", None, AIConfig(provider="x", api_key="k", model="m"), "ai", prov)
    assert r["warnings"] and "9.999" in r["warnings"][0] and "9.999" not in r["answer"]


def test_ai_malicious_plan_falls_back_to_deterministic():
    df, types, _ = sales_typed()
    prov = FakeProvider({"operation": "group_by", "group_by": "x'; DROP TABLE datasets;--"}, "")
    r = answer_question(df, types, "Qual produto apresentou maior faturamento?", None, AIConfig(provider="x", api_key="k", model="m"), "ai", prov)
    assert r["mode"] == "deterministic" and r["status"] == "ok" and r["warnings"]


def test_ai_mode_without_config_is_an_error_but_auto_works():
    df, types, _ = sales_typed()
    with pytest.raises(AIProviderError):
        answer_question(df, types, "Qual a média de preços?", None, AIConfig(), "ai")
    assert answer_question(df, types, "Qual a média de preços?", None, AIConfig(), "auto")["mode"] == "deterministic"


def test_extract_json_and_grounding_helpers():
    assert extract_json('Claro! ```json\n{"operation":"count_rows"}\n```') == {"operation": "count_rows"}
    with pytest.raises(AIProviderError):
        extract_json("sem json")
    assert ungrounded_numbers("O total é 1.234,50", {"x": 1234.5}) == []
    assert ungrounded_numbers("O total é 777", {"x": 1234.5}) == ["777"]
