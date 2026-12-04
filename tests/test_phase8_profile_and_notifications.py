"""Phase 8 tests for customer profile, addresses, password change, and notifications."""

from fastapi.testclient import TestClient


def _register_user(client: TestClient, email: str, mobile: str, name: str) -> dict[str, str]:
    client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "mobile_number": mobile,
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_profile_update_password_change_and_addresses_with_idor_protection(
    client: TestClient,
) -> None:
    """Verify profile edits, password updates, address CRUD, and cross-user isolation."""
    headers_a = _register_user(client, "usera@example.com", "9111111111", "User Alpha")
    headers_b = _register_user(client, "userb@example.com", "9222222222", "User Beta")

    # Update Alpha profile
    upd = client.put(
        "/api/profile",
        json={"full_name": "Alpha Updated", "mobile_number": "9111111119"},
        headers=headers_a,
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Alpha Updated"

    # Change Alpha password
    bad_pw = client.post(
        "/api/profile/change-password",
        json={
            "current_password": "WrongPassword1",
            "new_password": "NewPassword99",
            "confirm_password": "NewPassword99",
        },
        headers=headers_a,
    )
    assert bad_pw.status_code == 400

    good_pw = client.post(
        "/api/profile/change-password",
        json={
            "current_password": "Password123",
            "new_password": "NewPassword99",
            "confirm_password": "NewPassword99",
        },
        headers=headers_a,
    )
    assert good_pw.status_code == 200

    # Create address for Alpha
    addr_res = client.post(
        "/api/profile/addresses",
        json={
            "full_name": "Alpha Updated",
            "mobile_number": "9111111119",
            "address_line1": "101 Park Street",
            "city": "Kolkata",
            "state": "West Bengal",
            "pincode": "700016",
            "address_type": "home",
            "is_default": True,
        },
        headers=headers_a,
    )
    assert addr_res.status_code == 201
    addr_id = addr_res.json()["id"]

    # Beta CANNOT update or delete Alpha's address (IDOR prevention)
    idor_del = client.delete(f"/api/profile/addresses/{addr_id}", headers=headers_b)
    assert idor_del.status_code == 404

    # Alpha profile, checkout, and my-orders HTML pages render
    # (Log in Alpha via cookies to test HTML pages)
    client.post(
        "/api/auth/login",
        json={"email": "usera@example.com", "password": "NewPassword99"},
    )
    for page in ("/profile", "/checkout", "/my-orders"):
        r = client.get(page)
        assert r.status_code == 200

    # Alpha deletes own address
    del_ok = client.delete(f"/api/profile/addresses/{addr_id}", headers=headers_a)
    assert del_ok.status_code == 200
    assert client.get("/api/profile/addresses", headers=headers_a).json() == []
