import io

from openpyxl import load_workbook

from app.tests.conftest import import_dataset


def test_dashboard_empty_state_has_no_fake_data(client, auth):
    d = client.get("/api/analytics/dashboard", headers=auth).json()
    assert d["totals"] == {"datasets": 0, "records": 0, "files": 0, "reports": 0, "queries": 0}
    assert d["selected"] is None and d["average_quality"] is None and d["datasets"] == []


def test_dashboard_with_real_data(client, auth):
    ds_id = import_dataset(client, auth)
    d = client.get("/api/analytics/dashboard", headers=auth).json()
    assert d["totals"]["datasets"] == 1 and d["totals"]["records"] == 7 and d["totals"]["files"] == 1
    assert d["selected"]["id"] == ds_id and d["selected"]["charts"]
    assert all(c["data"] for c in d["selected"]["charts"])
    assert d["processing_history"][0]["operation"] == "import" and d["recent_activity"]


def test_run_analyses(client, auth):
    ds_id = import_dataset(client, auth)
    r = client.post(f"/api/analytics/{ds_id}/run", headers=auth, json={
        "kind": "group_by", "params": {"by": "Produto", "value": "Preço", "value2": "Quantidade", "agg": "sum"}})
    assert r.status_code == 200 and r.json()["result"]["data"][0]["label"] == "Mouse"
    r = client.post(f"/api/analytics/{ds_id}/run", headers=auth, json={"kind": "timeseries", "params": {"date": "Data", "freq": "M"}})
    assert [p["label"] for p in r.json()["result"]["data"]] == ["2024-01", "2024-02", "2024-03"]
    assert client.post(f"/api/analytics/{ds_id}/run", headers=auth, json={"kind": "correlation"}).status_code == 200
    r = client.post(f"/api/analytics/{ds_id}/run", headers=auth, json={"kind": "group_by", "params": {"by": "Inexistente"}})
    assert r.status_code == 422
    assert client.post(f"/api/analytics/{ds_id}/run", headers=auth, json={"kind": "sql"}).status_code == 422
    assert len(client.get(f"/api/analytics/{ds_id}/history", headers=auth).json()) == 3
    assert client.get(f"/api/analytics/{ds_id}/suggestions", headers=auth).json()


def test_ai_status_and_deterministic_query(client, auth):
    assert client.get("/api/ai/status", headers=auth).json()["ai_configured"] is False
    ds_id = import_dataset(client, auth)
    r = client.post("/api/ai/query", headers=auth, json={"dataset_id": ds_id, "question": "Qual produto apresentou maior faturamento?"})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "deterministic" and body["status"] == "ok" and "Mouse" in body["answer"]
    assert body["plan"]["operation"] == "group_by"
    r = client.post("/api/ai/query", headers=auth, json={"dataset_id": ds_id, "question": "Qual a cor do céu em Marte?"})
    assert r.json()["status"] == "unanswerable"
    r = client.post("/api/ai/query", headers=auth, json={"dataset_id": ds_id, "question": "Qual a média de preços?", "mode": "ai"})
    assert r.status_code == 503  # IA não configurada
    r = client.post("/api/ai/query", headers=auth, json={"dataset_id": ds_id, "question": "ab"})
    assert r.status_code == 422
    assert len(client.get("/api/ai/history", headers=auth).json()) == 2


def test_reports_lifecycle_and_export(client, auth):
    ds_id = import_dataset(client, auth)
    client.post("/api/ai/query", headers=auth, json={"dataset_id": ds_id, "question": "Existem valores inconsistentes?"})
    r = client.post("/api/reports", headers=auth, json={"dataset_id": ds_id, "title": "Vendas T1"})
    assert r.status_code == 201
    rep = r.json()
    assert rep["content"]["dataset"]["name"] == "vendas" and rep["content"]["queries"] and rep["content"]["charts"]
    assert client.get(f"/api/reports/{rep['id']}", headers=auth).status_code == 200
    x = client.get(f"/api/reports/{rep['id']}/export?format=xlsx", headers=auth)
    assert x.status_code == 200 and "Resumo" in load_workbook(io.BytesIO(x.content)).sheetnames
    c = client.get(f"/api/reports/{rep['id']}/export?format=csv", headers=auth)
    assert c.status_code == 200 and "Indicadores" in c.content.decode("utf-8-sig")
    assert client.delete(f"/api/reports/{rep['id']}", headers=auth).status_code == 204
    assert client.get("/api/reports", headers=auth).json() == []


def test_history_kinds(client, auth):
    ds_id = import_dataset(client, auth)
    client.post(f"/api/analytics/{ds_id}/run", headers=auth, json={"kind": "describe"})
    for kind in ("activity", "imports", "transformations", "analyses", "queries"):
        r = client.get(f"/api/history?kind={kind}", headers=auth)
        assert r.status_code == 200, kind
    assert len(client.get("/api/history?kind=analyses", headers=auth).json()) == 1
    assert client.get("/api/history?kind=segredo", headers=auth).status_code == 422
