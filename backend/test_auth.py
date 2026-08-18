import urllib.request
import urllib.error
import json

BASE_URL = "http://127.0.0.1:8001"


def post_request(endpoint, data):
    url = BASE_URL + endpoint

    request = urllib.request.Request(
        url,
        data=json.dumps(data).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request) as response:
            body = response.read().decode("utf-8")

            print(f"\n{endpoint}")
            print("Status:", response.status)
            print("Response:", body)

            return json.loads(body)

    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")

        print(f"\n{endpoint}")
        print("Status:", e.code)
        print("Error:", body)

        return None

    except urllib.error.URLError as e:
        print(f"\nCannot connect to backend.")
        print("Error:", e.reason)

        return None


def test_auth():

    # =========================
    # REGISTER
    # =========================

    print("========== REGISTER ==========")

    register_data = {
        "name": "Test User",
        "email": "testuser@example.com",
        "password": "password123"
    }

    register_response = post_request(
        "/auth/register",
        register_data
    )


    # =========================
    # LOGIN
    # =========================

    print("\n========== LOGIN ==========")

    login_data = {
        "email": "testuser@example.com",
        "password": "password123"
    }

    login_response = post_request(
        "/auth/login",
        login_data
    )


    # =========================
    # TOKEN
    # =========================

    if login_response:

        token = login_response.get("access_token")

        if token:
            print("\n========== AUTHENTICATION SUCCESS ==========")
            print("Login successful!")
            print("Token received:")
            print(token)

        else:
            print("\nLogin response received, but access_token was not found.")


if __name__ == "__main__":
    test_auth()