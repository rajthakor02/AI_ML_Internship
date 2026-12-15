import json
import os

import requests

API_URL = "https://jsonplaceholder.typicode.com/users"
OUTPUT_FOLDER = "output"
OUTPUT_FILE = os.path.join(OUTPUT_FOLDER, "users.json")
TIMEOUT_SECONDS = 10


def get_nested(data, *keys):
    """Safely read data["a"]["b"]. Returns None if any step is missing."""
    for key in keys:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def fetch_users():
    """Returns (data, None) on success, or (None, error_message) on failure."""
    try:
        response = requests.get(API_URL, timeout=TIMEOUT_SECONDS)
    except requests.exceptions.Timeout:
        return None, f"Request timed out after {TIMEOUT_SECONDS} seconds."
    except requests.exceptions.ConnectionError:
        return None, "Could not connect. Check your internet connection."
    except requests.exceptions.RequestException as err:
        return None, f"Request failed: {err}"

    try:
        response.raise_for_status()
    except requests.exceptions.HTTPError:
        return None, f"Server returned an error: HTTP {response.status_code}."

    try:
        data = response.json()
    except ValueError:
        return None, "Response was not valid JSON."

    if not isinstance(data, list):
        return None, "Unexpected response format: expected a list of users."

    return data, None


def extract_users(raw_users):
    """Keep only name, email, company and city. Returns (users, skipped_count)."""
    users = []
    skipped = 0

    for item in raw_users:
        name = get_nested(item, "name")
        email = get_nested(item, "email")
        company = get_nested(item, "company", "name")
        city = get_nested(item, "address", "city")

        if not name or not email:
            skipped += 1
            continue

        users.append({
            "name": name,
            "email": email,
            "company": company or "Unknown",
            "city": city or "Unknown",
        })

    return users, skipped


def save_users(users):
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(users, file, indent=2)


def collect_users():
    print("Fetching users...")
    raw_users, error = fetch_users()

    if error:
        print(f"Error: {error}")
        return None

    users, skipped = extract_users(raw_users)

    if not users:
        print("No valid users found in the response.")
        return None

    try:
        save_users(users)
    except OSError as err:
        print(f"Could not save file: {err}")
        return None

    print(f"Saved {len(users)} users to {OUTPUT_FILE}")
    if skipped:
        print(f"Skipped {skipped} record(s) with missing name or email.")
    return users


def show_users(users):
    print("Collected users:")
    if not users:
        print("No data yet. Choose option 1 first.")
        return

    print(f"{'Name':<22}{'Email':<28}{'Company':<20}{'City':<18}")
    print("-" * 88)
    for user in users:
        print(f"{user['name']:<22}{user['email']:<28}"
              f"{user['company']:<20}{user['city']:<18}")


def menu_selection():
    users = []
    menu = (
        "\n1 Fetch and Save Users\n"
        "2 Show Collected Users\n"
        "3 Exit"
    )

    while True:
        print(menu)

        try:
            slt = int(input("Select the option: "))
        except ValueError:
            print("Enter valid option.")
            continue

        if slt == 1:
            new_users = collect_users()
            if new_users is not None:
                users = new_users
        elif slt == 2:
            show_users(users)
        elif slt == 3:
            print("Goodbye.")
            break
        else:
            print("Enter valid option.")


def main():
    menu_selection()

main()