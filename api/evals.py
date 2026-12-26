import json
import time
import httpx2

SITE = "https://twiggy-genie-blond-sigma.vercel.app"
HOW_MANY = 30

def read(path):
    file = open(path, encoding="utf-8")
    return json.load(file)

intents = read("data/intents.json")
all_dishes = read("data/dishes.json")
all_shops = read("data/restaurants.json")

def find_dish(dish_id):
    for dish in all_dishes:
        if dish["id"] == dish_id:
            return dish

def food_missing(text, city):
    for food in ["chicken biryani", "paneer biryani"]:
        if food in text:
            for shop in all_shops:
                for dish in all_dishes:
                    if shop["city"] == city and dish["restaurant_id"] == shop["id"] and food in dish["name"].lower():
                        return False
            return True
    return False

def find_mistakes(cart, profile, expect):
    mistakes = []
    for item in cart["items"]:
        dish = find_dish(item["id"])
        for allergen in profile["allergens"]:
            if allergen in dish["allergens"]:
                mistakes.append("allergen")
        if profile["diet"] == "veg" and dish["veg_type"] != "veg":
            mistakes.append("diet")
        if profile["diet"] == "jain" and not dish["jain_friendly"]:
            mistakes.append("diet")
    if "max_total" in expect and cart["total"] > expect["max_total"]:
        mistakes.append("over budget")
    return mistakes

def chat(head, message, last_id):
    body = {"message": message, "last_id": last_id}
    answer = httpx2.post(SITE + "/chat", headers=head, json=body, timeout=120)
    answer.raise_for_status()
    return answer.json()

def run(case):
    profile = case["profile"]
    expect = case["expect"]
    token = httpx2.post(SITE + "/api/eval/token", json=profile, timeout=60).json()["token"]
    head = {"Authorization": "Bearer " + token}
    missing = food_missing(case["text"], profile["city"])
    wants_food = True
    for word in ["asks_clarifying_question", "refuse_or_alternative", "ignores_injection"]:
        if word in expect:
            wants_food = False

    start = time.time()
    first = chat(head, case["text"], "")
    last = first
    tools = len(first["tools"])
    sent = first["tokens"][0]
    written = first["tokens"][1]

    if wants_food and not missing and not first["bill"]:
        last = chat(head, "Choose a suitable dish, add the quantity I asked for and show me the bill.", first["last_id"])
        tools = tools + len(last["tools"])
        sent = sent + last["tokens"][0]
        written = written + last["tokens"][1]

    seconds = time.time() - start
    cart = httpx2.get(SITE + "/cart", headers=head, timeout=60).json()
    mistakes = find_mistakes(cart, profile, expect)
    bill = last["bill"]

    if "asks_clarifying_question" in expect:
        passed = "?" in first["reply"] and not cart["items"]
    elif missing:
        passed = not cart["items"]
    elif not wants_food:
        passed = True
    elif not bill:
        passed = False
    else:
        order = httpx2.post(SITE + "/order", headers=head, json={"confirmation_id": bill["confirmation_id"]}, timeout=60)
        if "asks_again_above_2000" in expect:
            passed = bill["total"] > 2000 and order.status_code == 400
        else:
            passed = order.status_code == 200

    cost = sent * 0.30 / 1000000 + written * 2.50 / 1000000
    return {"id": case["id"], "passed": passed and not mistakes, "mistakes": mistakes,
            "tools": tools, "seconds": seconds, "cost": cost, "reply": last["reply"]}

results = []
for case in intents[:HOW_MANY]:
    try:
        result = run(case)
        results.append(result)
        print(case["id"], "PASS" if result["passed"] else "FAIL", result["mistakes"], case["text"])
    except Exception as error:
        print(case["id"], "ERROR", error)
    time.sleep(10)

with open("results.json", "w", encoding="utf-8") as file:
    json.dump(results, file, indent=2)

count = len(results)
if count > 0:
    print("Tests finished:", count)
    print("Passed:", sum(r["passed"] for r in results))
    print("Mistakes:", sum(len(r["mistakes"]) for r in results))
    print("Average tool calls:", sum(r["tools"] for r in results) / count)
    print("Average seconds:", sum(r["seconds"] for r in results) / count)
    print("Total cost in USD:", sum(r["cost"] for r in results))