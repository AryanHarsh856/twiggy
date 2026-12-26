import os
from mcp.server.transport_security import TransportSecuritySettings
import contextlib
from fastapi.security import HTTPAuthorizationCredentials
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel
import main
import chat

class FoundDish(BaseModel):
    id: str
    name: str
    price: int
    minutes: int

class Shop(BaseModel):
    id: str
    name: str
    rating: float
    dishes: list[FoundDish]

class MenuDish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float

class Message(BaseModel):
    message: str

class CartLine(BaseModel):
    id: str
    name: str
    price: int
    quantity: int

class Cart(BaseModel):
    items: list[CartLine]
    total: int

class Bill(BaseModel):
    confirmation_id: str
    items: str
    total: int

class Placed(BaseModel):
    order_id: int
    total: int

class Status(BaseModel):
    order_id: int
    status: str

mcp = MCPServer("Twiggy")

def get_card(ctx):
    header = ctx.headers.get("authorization", "")
    token = header.replace("Bearer ", "")
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

def run(function, *values):
    try:
        return function(*values)
    except main.HTTPException as error:
        raise ToolError(error.detail)

@mcp.tool()
def search_restaurants(ctx: Context, cuisine: str = "", rating: float = 0,
                       veg_only: bool = False, max_price: int = 0,
                       max_minutes: int = 0, min_spice: int = 0) -> list[Shop]:
    """Find open restaurants and safe dishes for the user."""
    card = get_card(ctx)
    return run(main.restaurants, cuisine, rating, veg_only, max_price, max_minutes, min_spice, card)

@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str) -> list[MenuDish]:
    """Show the safe dishes of one restaurant."""
    card = get_card(ctx)
    return run(main.menu, restaurant_id, card)

@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1) -> Message:
    """Put a dish in the cart. quantity is the new total. Use 0 to remove the dish."""
    card = get_card(ctx)
    item = main.CartItem(dish_id=dish_id, quantity=quantity)
    return run(main.add_to_cart, item, card)

@mcp.tool()
def view_cart(ctx: Context) -> Cart:
    """Show the dishes and total in the user's cart."""
    card = get_card(ctx)
    return run(main.view_cart, card)

@mcp.tool()
def preview_order(ctx: Context) -> Bill:
    """Show the bill. Show it to the user and wait for their yes."""
    card = get_card(ctx)
    return run(main.preview_order, card)

@mcp.tool()
def place_order(ctx: Context, confirmation_id: str, confirm_large: bool = False) -> Placed:
    """Order only after the user says yes. Above 2000, ask the user again, then set confirm_large."""
    card = get_card(ctx)
    order = main.Order(confirmation_id=confirmation_id, confirm_large=confirm_large)
    return run(main.place_order, order, card)

@mcp.tool()
def track_order(ctx: Context, order_id: int) -> Status:
    """Show the status of an order."""
    card = get_card(ctx)
    return run(main.track_order, order_id, card)

@mcp.tool()
def cancel_order(ctx: Context, order_id: int) -> Status:
    """Cancel an order."""
    card = get_card(ctx)
    return run(main.cancel_order, order_id, card)

host = os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "localhost")
security = TransportSecuritySettings(allowed_hosts=[host, "localhost:*", "127.0.0.1:*"])
mcp_app = mcp.streamable_http_app(stateless_http=True, json_response=True, transport_security=security)

@contextlib.asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield

app = main.app
app.include_router(chat.router)
app.router.lifespan_context = lifespan
app.mount("/", mcp_app)


from fastapi.responses import JSONResponse
from fastapi.concurrency import run_in_threadpool

@app.middleware("http")
async def need_token(request, call_next):
    if request.url.path.startswith("/mcp"):
        token = request.headers.get("authorization", "").replace("Bearer ", "")
        card = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        try:
            await run_in_threadpool(main.me, card)
        except main.HTTPException:
            return JSONResponse({"error": "Please log in"}, status_code=401)
    return await call_next(request)