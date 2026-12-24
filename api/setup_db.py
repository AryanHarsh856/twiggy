import json
import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

tables = """
CREATE TABLE IF NOT EXISTS restaurants (
  id TEXT PRIMARY KEY, name TEXT, city TEXT, cuisine TEXT, description TEXT,
  lat REAL, lng REAL, rating REAL, open_hours TEXT, is_open BOOLEAN, price_band INTEGER);

CREATE TABLE IF NOT EXISTS dishes (
  id TEXT PRIMARY KEY, restaurant_id TEXT REFERENCES restaurants(id), name TEXT,
  veg_type TEXT, jain_friendly BOOLEAN, spice_level INTEGER, allergens TEXT[],
  price INTEGER, prep_minutes INTEGER, rating REAL);

CREATE TABLE IF NOT EXISTS users (
  id SERIAL PRIMARY KEY, email TEXT UNIQUE, password TEXT,
  diet TEXT NOT NULL CHECK (diet IN ('veg','jain','eggetarian','nonveg')),
  allergens TEXT[] NOT NULL, city TEXT NOT NULL, address TEXT, budget INTEGER,
  lat REAL, lng REAL);

CREATE TABLE IF NOT EXISTS tokens (
  token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  expires_at TIMESTAMP NOT NULL);

CREATE TABLE IF NOT EXISTS cart_items (
  user_id INTEGER REFERENCES users(id), dish_id TEXT REFERENCES dishes(id),
  quantity INTEGER CHECK (quantity > 0), PRIMARY KEY (user_id, dish_id));

CREATE TABLE IF NOT EXISTS confirmations (
  id TEXT PRIMARY KEY, user_id INTEGER REFERENCES users(id), items TEXT,
  total INTEGER, expires_at TIMESTAMP, used BOOLEAN DEFAULT false);

CREATE TABLE IF NOT EXISTS orders (
  id SERIAL PRIMARY KEY, user_id INTEGER REFERENCES users(id),
  confirmation_id TEXT UNIQUE REFERENCES confirmations(id), items TEXT,
  total INTEGER, placed_at TIMESTAMP DEFAULT now(), cancelled BOOLEAN DEFAULT false);
"""

add_restaurant = """
INSERT INTO restaurants VALUES (%(id)s, %(name)s, %(city)s, %(cuisine)s, %(description)s,
  %(lat)s, %(lng)s, %(rating)s, %(open_hours)s, %(is_open)s, %(price_band)s)
ON CONFLICT DO NOTHING
"""

add_dish = """
INSERT INTO dishes VALUES (%(id)s, %(restaurant_id)s, %(name)s, %(veg_type)s, %(jain_friendly)s,
  %(spice_level)s, %(allergens)s, %(price)s, %(prep_minutes)s, %(rating)s)
ON CONFLICT DO NOTHING
"""

def read(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)

with psycopg.connect(os.getenv("DATABASE_URL")) as db:
    db.execute(tables)
    db.cursor().executemany(add_restaurant, read("data/restaurants.json"))
    db.cursor().executemany(add_dish, read("data/dishes.json"))

print("Database is ready")