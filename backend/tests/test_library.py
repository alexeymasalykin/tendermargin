from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_contractor_library_crud_upsert_search_and_isolation(
    auth_client: AsyncClient, other_auth_client: AsyncClient
) -> None:
    # Create
    r1 = await auth_client.post(
        "/api/v1/library/contractor",
        json={
            "fsnb_code": "ГЭСН15-02-016-01",
            "name": "Штукатурка стен",
            "unit": "м²",
            "price": 550.0,
        },
    )
    assert r1.status_code == 201
    item_id = r1.json()["id"]
    assert r1.json()["price"] == 550.0

    # Upsert same code updates existing row
    r2 = await auth_client.post(
        "/api/v1/library/contractor",
        json={
            "fsnb_code": "ГЭСН15-02-016-01",
            "name": "Штукатурка стен по маякам",
            "unit": "м²",
            "price": 600.0,
        },
    )
    assert r2.status_code == 201
    assert r2.json()["id"] == item_id
    assert r2.json()["price"] == 600.0

    # Search
    ls = await auth_client.get("/api/v1/library/contractor?q=маякам")
    assert ls.status_code == 200
    assert len(ls.json()) == 1

    # Update by id
    upd = await auth_client.put(
        f"/api/v1/library/contractor/{item_id}",
        json={"price": 620.0},
    )
    assert upd.status_code == 200
    assert upd.json()["price"] == 620.0

    # Tenant isolation: other user cannot see, update, or delete
    other_ls = await other_auth_client.get("/api/v1/library/contractor")
    assert other_ls.status_code == 200
    assert other_ls.json() == []

    other_upd = await other_auth_client.put(
        f"/api/v1/library/contractor/{item_id}",
        json={"price": 1.0},
    )
    assert other_upd.status_code == 404

    other_del = await other_auth_client.delete(f"/api/v1/library/contractor/{item_id}")
    assert other_del.status_code == 404

    # Delete by owner
    d = await auth_client.delete(f"/api/v1/library/contractor/{item_id}")
    assert d.status_code == 204
    ls_after = await auth_client.get("/api/v1/library/contractor")
    assert ls_after.json() == []


@pytest.mark.asyncio
async def test_supplier_library_crud_upsert_conflict_and_isolation(
    auth_client: AsyncClient, other_auth_client: AsyncClient
) -> None:
    r1 = await auth_client.post(
        "/api/v1/library/supplier",
        json={
            "name": "Кабель ВВГнг 3х1,5",
            "supplier_name": "Кабель ВВГнг 3*1.5 ООО Электро",
            "unit": "м",
            "price": 85.0,
        },
    )
    assert r1.status_code == 201
    item_id = r1.json()["id"]
    assert r1.json()["normalized_name"] == "кабель ввгнг 3х1,5"

    # Upsert with extra whitespace / different case hits same normalized key
    r2 = await auth_client.post(
        "/api/v1/library/supplier",
        json={
            "name": "  КАБЕЛЬ   ВВГНГ 3х1,5 ",
            "supplier_name": "Кабель ВВГнг 3*1.5 (новый)",
            "unit": "м",
            "price": 90.0,
        },
    )
    assert r2.status_code == 201
    assert r2.json()["id"] == item_id
    assert r2.json()["price"] == 90.0

    # Create second entry with different unit, then try updating unit to cause 409 conflict
    r3 = await auth_client.post(
        "/api/v1/library/supplier",
        json={
            "name": "Кабель ВВГнг 3х1,5",
            "supplier_name": "Бухта 100м",
            "unit": "100 м",
            "price": 8200.0,
        },
    )
    assert r3.status_code == 201
    item2_id = r3.json()["id"]

    conflict = await auth_client.put(
        f"/api/v1/library/supplier/{item2_id}",
        json={"unit": "м"},
    )
    assert conflict.status_code == 409

    # Successful update of unit (non-conflicting) and supplier_name + search + tenant isolation
    ok_upd = await auth_client.put(
        f"/api/v1/library/supplier/{item2_id}",
        json={"unit": "бухт", "supplier_name": "Бухта 100м ГОСТ", "price": 8100.0},
    )
    assert ok_upd.status_code == 200
    assert ok_upd.json()["unit"] == "бухт"
    assert ok_upd.json()["price"] == 8100.0

    search_res = await auth_client.get("/api/v1/library/supplier?q=ГОСТ")
    assert search_res.status_code == 200
    assert len(search_res.json()) == 1

    # Whitespace-only name must be rejected (422)
    ws_bad = await auth_client.post(
        "/api/v1/library/supplier",
        json={"name": "   ", "price": 100.0},
    )
    assert ws_bad.status_code == 422

    # Tenant isolation on GET, PUT, DELETE
    assert (await other_auth_client.get("/api/v1/library/supplier")).json() == []
    assert (
        await other_auth_client.put(f"/api/v1/library/supplier/{item_id}", json={"price": 1.0})
    ).status_code == 404
    assert (await other_auth_client.delete(f"/api/v1/library/supplier/{item_id}")).status_code == 404

    # Owner delete
    assert (await auth_client.delete(f"/api/v1/library/supplier/{item_id}")).status_code == 204
    assert (await auth_client.delete(f"/api/v1/library/supplier/{item2_id}")).status_code == 204
