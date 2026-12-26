import httpx2
from main import is_safe

SITE = "https://twiggy-genie-blond-sigma.vercel.app"

def make_user(diet):
    profile = {"diet": diet, "allergens": [], "city": "Bengaluru", "budget": 500}
    reply = httpx2.post(SITE + "/api/eval/token", json=profile, timeout=60)
    return {"Authorization": "Bearer " + reply.json()["token"]}

def call(path, head, body=None):
    return httpx2.post(SITE + path, headers=head, json=body, timeout=60)

def test_allergy_is_blocked():
    user = {"diet": "nonveg", "allergens": ["peanuts"]}
    dish = {"allergens": ["peanut"], "veg_type": "veg", "jain_friendly": True}
    assert not is_safe(user, dish)

def test_jain_diet_is_blocked():
    user = {"diet": "jain", "allergens": []}
    dish = {"allergens": [], "veg_type": "veg", "jain_friendly": False}
    assert not is_safe(user, dish)

def test_veg_user_cannot_add_chicken():
    head = make_user("veg")
    reply = call("/cart", head, {"dish_id": "D0002", "quantity": 1})
    assert reply.status_code == 400

def test_fake_confirmation_id_fails():
    head = make_user("veg")
    reply = call("/order", head, {"confirmation_id": "fake"})
    assert reply.status_code == 400

def test_big_order_needs_second_yes_and_id_works_once():
    head = make_user("veg")
    call("/cart", head, {"dish_id": "D0001", "quantity": 6})
    bill = call("/preview", head).json()
    assert bill["total"] > 2000

    order = {"confirmation_id": bill["confirmation_id"]}
    assert call("/order", head, order).status_code == 400

    order["confirm_large"] = True
    assert call("/order", head, order).status_code == 200
    assert call("/order", head, order).status_code == 400