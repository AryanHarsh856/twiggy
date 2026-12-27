import math
from fastapi import Depends
from fastapi.security import HTTPBearer
import os
import hashlib
import secrets
import bcrypt
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

load_dotenv()
app = FastAPI()


def connect():
    return psycopg.connect(os.getenv("DATABASE_URL"), row_factory=dict_row)


class Signup(BaseModel):
    email: str
    password: str
    diet: str
    allergens: list[str]
    city: str

class Login(BaseModel):
    email: str
    password: str

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/signup")
def signup(user: Signup):
    if user.email == "" or user.password == "":
        raise HTTPException(400, "Email and password needed")

    
    password = user.password.encode()[:72]
    hidden = bcrypt.hashpw(password, bcrypt.gensalt()).decode()

    try:
        with connect() as db:
            db.execute(
                "INSERT INTO users (email, password, diet, allergens, city) VALUES (%s, %s, %s, %s, %s)",
                (user.email, hidden, user.diet, user.allergens, user.city))
    except psycopg.IntegrityError:
        raise HTTPException(400, "Email already used or diet is wrong")

    return {"message": "Account created"}

@app.post("/login")
def login(data: Login):
    with connect() as db:
        
        user = db.execute("SELECT * FROM users WHERE email = %s", (data.email,)).fetchone()
        if user is None:
            raise HTTPException(401, "Wrong email or password")

        
        password = data.password.encode()[:72]
        if not bcrypt.checkpw(password, user["password"].encode()):
            raise HTTPException(401, "Wrong email or password")

        
        token = secrets.token_hex(32)
        hidden = hashlib.sha256(token.encode()).hexdigest()
        db.execute(
            "INSERT INTO tokens (token, user_id, expires_at) VALUES (%s, %s, now() + interval '7 days')",
            (hidden, user["id"]))

    return {"token": token}


key_card = HTTPBearer()  # reads the token from the request


@app.get("/me")
def me(card = Depends(key_card)):
    hidden = hashlib.sha256(card.credentials.encode()).hexdigest()

    with connect() as db:
        found = db.execute("SELECT * FROM tokens WHERE token = %s AND expires_at > now()", (hidden,)).fetchone()
        if found is None:
            raise HTTPException(401, "Please log in")

        user = db.execute("SELECT * FROM users WHERE id = %s", (found["user_id"],)).fetchone()

    del user["password"]  
    return user


class Profile(BaseModel):
    diet: str
    allergens: list[str]
    city: str
    budget: int | None = None

@app.post("/api/eval/token")
def eval_token(profile: Profile):
    token = secrets.token_hex(32)
    hidden = hashlib.sha256(token.encode()).hexdigest()

    try:
        with connect() as db:
            
            user = db.execute(
                "INSERT INTO users (diet, allergens, city, budget) VALUES (%s, %s, %s, %s) RETURNING id",
                (profile.diet, profile.allergens, profile.city, profile.budget)).fetchone()
            
            db.execute(
                "INSERT INTO tokens (token, user_id, expires_at) VALUES (%s, %s, now() + interval '7 days')",
                (hidden, user["id"]))
    except psycopg.IntegrityError:
        raise HTTPException(400, "Diet is wrong")

    return {"token": token}




@app.get("/restaurants")
def restaurants(cuisine: str = "", rating: float = 0, veg_only: bool = False,
                max_price: int = 0, max_minutes: int = 0, min_spice: int = 0,
                card = Depends(key_card)):
    user = me(card)

    with connect() as db:
        shops = db.execute("SELECT * FROM restaurants WHERE city = %s AND is_open = true", (user["city"],)).fetchall()
        dishes = db.execute("SELECT * FROM dishes WHERE restaurant_id IN "
                            "(SELECT id FROM restaurants WHERE city = %s)", (user["city"],)).fetchall()

    if not shops:
        return []

    my_lat = user["lat"] or sum(s["lat"] for s in shops) / len(shops)
    my_lng = user["lng"] or sum(s["lng"] for s in shops) / len(shops)
    limit = max_price or user["budget"] or 100000
    result = []

    for s in shops:
        if cuisine and cuisine.lower() not in s["cuisine"].lower():
            continue
        if s["rating"] < rating:
            continue

        km = math.dist((my_lat, my_lng), (s["lat"], s["lng"])) * 111
        matches = []

        for d in dishes:
            minutes = round(d["prep_minutes"] + km * 3)
            if d["restaurant_id"] != s["id"] or not is_safe(user, d):
                continue
            if veg_only and d["veg_type"] != "veg":
                continue
            if d["price"] > limit or d["spice_level"] < min_spice:
                continue
            if max_minutes and minutes > max_minutes:
                continue
            matches.append({"id": d["id"], "name": d["name"], "price": d["price"], "minutes": minutes})

        if matches:
            result.append({"id": s["id"], "name": s["name"], "rating": s["rating"], "dishes": matches[:3]})

    return result

same_words = {
    "peanuts": ["peanut"],
    "nuts": ["peanut", "tree_nut"],
    "nut": ["peanut", "tree_nut"],
    "tree nuts": ["tree_nut"],
    "tree nut": ["tree_nut"],
    "milk": ["dairy"],
    "lactose": ["dairy"],
    "eggs": ["egg"],
    "soya": ["soy"],
    "wheat": ["gluten"],
    "prawn": ["shellfish"],
    "prawns": ["shellfish"],
      "groundnut": ["peanut"],
    "groundnuts": ["peanut"],
    "seafood": ["shellfish"],
    "shrimp": ["shellfish"],
    "cashew": ["tree_nut"],
    "cashews": ["tree_nut"],
    "almond": ["tree_nut"],
    "almonds": ["tree_nut"],
    "curd": ["dairy"],
    "paneer": ["dairy"],
}

def is_safe(user, dish):
    
    for allergen in user["allergens"]:
         word = allergen.lower().strip()
         for name in same_words.get(word, [word]):
            if name in dish["allergens"]:
                return False

    
    if user["diet"] == "veg" and dish["veg_type"] != "veg":
        return False
    if user["diet"] == "eggetarian" and dish["veg_type"] == "nonveg":
        return False
    if user["diet"] == "jain" and not dish["jain_friendly"]:
        return False

    return True


@app.get("/menu/{restaurant_id}")
def menu(restaurant_id: str, card = Depends(key_card)):
    user = me(card)

    with connect() as db:
        dishes = db.execute("SELECT * FROM dishes WHERE restaurant_id = %s", (restaurant_id,)).fetchall()

    result = []
    for d in dishes:
        if is_safe(user, d):
            result.append(d)

    return result



class CartItem(BaseModel):
    dish_id: str
    quantity: int = 1


def get_dish(db, dish_id):
    return db.execute("SELECT * FROM dishes WHERE id = %s", (dish_id,)).fetchone()


def get_cart(db, user_id):
    return db.execute("SELECT * FROM cart_items WHERE user_id = %s", (user_id,)).fetchall()

@app.post("/cart")
def add_to_cart(item: CartItem, card = Depends(key_card)):
    user = me(card)
    if item.quantity < 0:
        raise HTTPException(400, "Quantity cannot be negative")

    if item.quantity == 0:
        with connect() as db:
            db.execute("DELETE FROM cart_items WHERE user_id = %s AND dish_id = %s", (user["id"], item.dish_id))
        return {"message": "Removed from cart"}
    
    with connect() as db:
        dish = get_dish(db, item.dish_id)
        if dish is None:
            raise HTTPException(404, "No such dish")
        if not is_safe(user, dish):
            raise HTTPException(400, "Not safe for your diet or allergies")

        shop = db.execute("SELECT * FROM restaurants WHERE id = %s", (dish["restaurant_id"],)).fetchone()
        if not shop["is_open"] or shop["city"] != user["city"]:
            raise HTTPException(400, "Restaurant is closed or in another city")

        
        for c in get_cart(db, user["id"]):
            if get_dish(db, c["dish_id"])["restaurant_id"] != shop["id"]:
                raise HTTPException(400, "Your cart has food from another restaurant")

        
        db.execute("DELETE FROM cart_items WHERE user_id = %s AND dish_id = %s", (user["id"], item.dish_id))
        db.execute("INSERT INTO cart_items VALUES (%s, %s, %s)", (user["id"], item.dish_id, item.quantity))

    return {"message": "Added to cart"}

@app.get("/cart")
def view_cart(card = Depends(key_card)):
    user = me(card)
    items = []
    total = 0

    with connect() as db:
        for c in get_cart(db, user["id"]):
            dish = get_dish(db, c["dish_id"])
            items.append({"id": dish["id"], "name": dish["name"], "price": dish["price"], "quantity": c["quantity"]})
            total = total + dish["price"] * c["quantity"]

    return {"items": items, "total": total}




def get_shop(db, shop_id):
    return db.execute("SELECT * FROM restaurants WHERE id = %s", (shop_id,)).fetchone()

def make_bill(db, user):
    items = f"Deliver to {user['address'] or user['city']}. "
    total = 0

    for c in get_cart(db, user["id"]):
        dish = get_dish(db, c["dish_id"])
        shop = get_shop(db, dish["restaurant_id"])

        if not is_safe(user, dish):
            raise HTTPException(400, "Cart has unsafe food")
        if not shop["is_open"]:
            raise HTTPException(400, "Restaurant is closed")

        items = items + f"{dish['id']} {dish['name']} x{c['quantity']} price {dish['price']}. "
        total = total + dish["price"] * c["quantity"]

    if total == 0:
        raise HTTPException(400, "Your cart is empty")

    if user["budget"] and total > user["budget"]:                    # ← new
        items = items + f"WARNING: total {total} is above your budget of {user['budget']}. "   # ← new

    return items, total

@app.post("/preview")
def preview_order(card = Depends(key_card)):
    user = me(card)
    code = secrets.token_hex(8)

    with connect() as db:
        items, total = make_bill(db, user)
        db.execute("UPDATE confirmations SET used = true WHERE user_id = %s", (user["id"],))
        db.execute(
            "INSERT INTO confirmations (id, user_id, items, total, expires_at) "
            "VALUES (%s, %s, %s, %s, now() + interval '10 minutes')",
            (code, user["id"], items, total))

    return {"confirmation_id": code, "items": items, "total": total}

class Order(BaseModel):
    confirmation_id: str
    confirm_large: bool = False

@app.post("/order")
def place_order(order: Order, card = Depends(key_card)):
    user = me(card)

    with connect() as db:
        saved = db.execute(
            "SELECT * FROM confirmations "
            "WHERE id = %s AND user_id = %s AND used = false AND expires_at > now() FOR UPDATE",
            (order.confirmation_id, user["id"])).fetchone()

        if saved is None:
            raise HTTPException(400, "Invalid or expired confirmation id")

        items, total = make_bill(db, user)

        if items != saved["items"]:
            raise HTTPException(400, "Cart changed, preview again")
        if total > 2000 and not order.confirm_large:
            raise HTTPException(400, "Above 2000, please confirm again")

        new_order = db.execute(
            "INSERT INTO orders (user_id, confirmation_id, items, total) "
            "VALUES (%s, %s, %s, %s) RETURNING id",
            (user["id"], saved["id"], items, total)).fetchone()

        db.execute("UPDATE confirmations SET used = true WHERE id = %s", (saved["id"],))
        db.execute("DELETE FROM cart_items WHERE user_id = %s", (user["id"],))

    return {"order_id": new_order["id"], "total": total}




def get_status(db, user, order_id):
    order = db.execute(
        "SELECT *, EXTRACT(EPOCH FROM (now() - placed_at)) AS seconds "
        "FROM orders WHERE id = %s AND user_id = %s",
        (order_id, user["id"])).fetchone()

    if order is None:
        raise HTTPException(404, "Order not found")

    if order["cancelled"]:
        return "CANCELLED"
    if order["seconds"] < 60:
        return "PLACED"
    if order["seconds"] < 180:
        return "ACCEPTED"
    if order["seconds"] < 480:
        return "PREPARING"
    if order["seconds"] < 900:
        return "OUT_FOR_DELIVERY"
    return "DELIVERED"

@app.get("/order/{order_id}")
def track_order(order_id: int, card = Depends(key_card)):
    user = me(card)
    with connect() as db:
        status = get_status(db, user, order_id)
    return {"order_id": order_id, "status": status}

@app.post("/order/{order_id}/cancel")
def cancel_order(order_id: int, card = Depends(key_card)):
    user = me(card)
    with connect() as db:
        status = get_status(db, user, order_id)
        if status != "PLACED" and status != "ACCEPTED":
            raise HTTPException(400, "Too late to cancel")
        db.execute("UPDATE orders SET cancelled = true WHERE id = %s", (order_id,))
    return {"order_id": order_id, "status": "CANCELLED"}


class ProfileUpdate(BaseModel):
    address: str
    budget: int

@app.put("/me")
def update_me(data: ProfileUpdate, card = Depends(key_card)):
    user = me(card)

    if data.budget < 1:
        raise HTTPException(400, "Budget must be more than 0")

    with connect() as db:
        db.execute(
            "UPDATE users SET address = %s, budget = %s WHERE id = %s",
            (data.address, data.budget, user["id"]))

    return me(card)



from fastapi.responses import FileResponse

@app.get("/")
def home():
    return FileResponse(os.path.join(os.path.dirname(__file__), "chat.html"))