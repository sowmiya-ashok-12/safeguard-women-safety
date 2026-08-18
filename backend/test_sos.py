import urllib.request
import urllib.error
import json
import getpass

BASE_URL = "http://127.0.0.1:8001"


def login():
    print("\n========== LOGIN ==========")

    email = input("Email: ")
    password = getpass.getpass("Password: ")

    data = json.dumps({
        "email": email,
        "password": password
    }).encode("utf-8")

    request = urllib.request.Request(
        BASE_URL + "/auth/login",
        data=data,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request) as response:
            result = json.loads(response.read().decode())

            print("Login Status:", response.status)

            token = result.get("access_token")

            if not token:
                print("Login response:", result)
                return None

            print("Login successful!")
            return token

    except urllib.error.HTTPError as e:
        print("Login failed:", e.code)
        print(e.read().decode())
        return None


def sos_activate(token):
    print("\n========== SOS ACTIVATION ==========")

    request = urllib.request.Request(
        BASE_URL + "/sos",
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {token}"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request) as response:
            result = json.loads(response.read().decode())

            print("Status:", response.status)
            print("Response:", json.dumps(result, indent=2))

            return result

    except urllib.error.HTTPError as e:
        print("Status:", e.code)
        print("Error:", e.read().decode())
        return None


def sos_status(token):
    print("\n========== SOS STATUS ==========")

    request = urllib.request.Request(
        BASE_URL + "/sos/status",
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {token}"
        },
        method="GET"
    )

    try:
        with urllib.request.urlopen(request) as response:
            result = json.loads(response.read().decode())

            print("Status:", response.status)
            print("Response:", json.dumps(result, indent=2))

            return result

    except urllib.error.HTTPError as e:
        print("Status:", e.code)
        print("Error:", e.read().decode())
        return None


def sos_cancel(token):
    print("\n========== SOS CANCEL ==========")

    request = urllib.request.Request(
        BASE_URL + "/sos/cancel",
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {token}"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request) as response:
            result = json.loads(response.read().decode())

            print("Status:", response.status)
            print("Response:", json.dumps(result, indent=2))

            return result

    except urllib.error.HTTPError as e:
        print("Status:", e.code)
        print("Error:", e.read().decode())
        return None


if __name__ == "__main__":

    token = login()

    if token:

        activated = sos_activate(token)

        if activated:
            sos_status(token)
            sos_cancel(token)
            sos_status(token)

    print("\n========== TEST COMPLETE ==========")