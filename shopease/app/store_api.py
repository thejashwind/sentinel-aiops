"""JSON e-commerce API endpoints for ShopEase (catalog, cart, wishlist, auth, orders, newsletter)."""

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.auth import (
    attach_visitor_cookie,
    clear_session_cookie,
    get_request_identity,
    set_session_cookie,
)
from app.catalog_data import COUPON_RULES
from app.database import (
    add_to_cart,
    add_to_wishlist,
    cancel_order,
    create_order,
    get_cart,
    get_category_summaries,
    get_order,
    get_product,
    get_related_products,
    get_user_by_id,
    get_wishlist,
    list_orders,
    merge_guest_data,
    move_wishlist_to_cart,
    query_products,
    register_user,
    remove_from_cart,
    remove_from_wishlist,
    subscribe_newsletter,
    update_cart_quantity,
    update_user_profile,
    verify_user,
)
from app.failures import is_active
from app.logger import logger

api_router = APIRouter(prefix="/api", tags=["ShopEase Storefront API"])


class CartItemAddRequest(BaseModel):
    product_id: int = Field(..., ge=1)
    quantity: int = Field(default=1, ge=1, le=20)


class CartItemUpdateRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=20)


class CouponCheckRequest(BaseModel):
    coupon_code: str = Field(default="", max_length=32)


class WishlistAddRequest(BaseModel):
    product_id: int = Field(..., ge=1)


class LoginApiRequest(BaseModel):
    email: str
    password: str


class RegisterApiRequest(BaseModel):
    name: str
    email: str
    password: str
    phone: str = ""


class ProfileApiRequest(BaseModel):
    name: str
    phone: str = ""
    default_address: str = ""
    city: str = ""
    state: str = ""
    postal_code: str = ""


class CheckoutApiRequest(BaseModel):
    full_name: str
    email: str
    phone: str
    address: str
    city: str
    state: str
    postal_code: str
    payment_method: str
    payment_note: str = ""
    coupon_code: str = ""


class NewsletterRequest(BaseModel):
    email: str


def _parse_float(raw: str | None) -> float | None:
    if raw is None or not raw.strip():
        return None
    try:
        val = float(raw)
        return val if val >= 0 else None
    except ValueError:
        return None


def _db_unavailable(endpoint: str, exc: ConnectionError) -> JSONResponse:
    logger.error(f"Database error on {endpoint}: {exc}")
    return JSONResponse(status_code=503, content={"detail": "Database connection failed"})


def _json_with_visitor(payload: dict, owner_key: str, status_code: int = 200) -> JSONResponse:
    resp = JSONResponse(status_code=status_code, content=payload)
    attach_visitor_cookie(resp, owner_key)
    return resp


@api_router.get("/categories")
def api_categories() -> JSONResponse:
    """List all 10 shopping categories with product counts."""
    try:
        categories = get_category_summaries()
        return JSONResponse(content={"categories": categories, "total": len(categories)})
    except ConnectionError as exc:
        return _db_unavailable("GET /api/categories", exc)


@api_router.get("/products")
def api_products(
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    min_price: str | None = Query(default=None),
    max_price: str | None = Query(default=None),
    min_rating: str | None = Query(default=None),
    in_stock: bool = Query(default=False),
    discounted: bool = Query(default=False),
    featured: bool = Query(default=False),
    bestseller: bool = Query(default=False),
    new_arrival: bool = Query(default=False),
    sort: str = Query(default="popularity"),
) -> JSONResponse:
    """Search, filter, and sort products (preserving {products: [...]} structure)."""
    try:
        products = query_products(
            category_slug=category,
            q=q,
            min_price=_parse_float(min_price),
            max_price=_parse_float(max_price),
            min_rating=_parse_float(min_rating),
            in_stock_only=in_stock,
            discounted_only=discounted,
            featured_only=featured,
            bestseller_only=bestseller,
            new_arrival_only=new_arrival,
            sort_by=sort,
        )
        return JSONResponse(content={"products": products, "total": len(products)})
    except ConnectionError as exc:
        return _db_unavailable("GET /api/products", exc)


@api_router.get("/products/{product_id}")
def api_product_detail(product_id: int) -> JSONResponse:
    """Fetch full product details, specs, gallery URLs, and related items."""
    try:
        product = get_product(product_id)
        if not product:
            return JSONResponse(status_code=404, content={"detail": "Product not found"})
        related = get_related_products(product_id, product["category_slug"], limit=4)
        return JSONResponse(content={"product": product, "related": related})
    except ConnectionError as exc:
        return _db_unavailable(f"GET /api/products/{product_id}", exc)


@api_router.get("/offers")
def api_offers() -> JSONResponse:
    """Return active coupons and top discounted products."""
    try:
        deals = query_products(discounted_only=True, sort_by="discount")
        return JSONResponse(content={"coupons": list(COUPON_RULES.values()), "deals": deals})
    except ConnectionError as exc:
        return _db_unavailable("GET /api/offers", exc)


@api_router.get("/cart")
def api_get_cart(request: Request, coupon: str | None = Query(default=None)) -> JSONResponse:
    """Fetch persistent shopping cart with totals and optional coupon validation."""
    _, owner_key = get_request_identity(request)
    try:
        cart = get_cart(owner_key, coupon_code=coupon)
        return _json_with_visitor({"cart": cart}, owner_key)
    except ConnectionError as exc:
        return _db_unavailable("GET /api/cart", exc)


@api_router.post("/cart/items")
def api_add_cart_item(request: Request, payload: CartItemAddRequest) -> JSONResponse:
    """Add a product to the persistent SQLite shopping cart."""
    _, owner_key = get_request_identity(request)
    try:
        ok, msg, cart = add_to_cart(owner_key, payload.product_id, payload.quantity)
        status = 200 if ok else 400
        return _json_with_visitor({"ok": ok, "message": msg, "cart": cart}, owner_key, status_code=status)
    except ConnectionError as exc:
        return _db_unavailable("POST /api/cart/items", exc)


@api_router.patch("/cart/items/{product_id}")
def api_update_cart_item(
    request: Request, product_id: int, payload: CartItemUpdateRequest
) -> JSONResponse:
    """Update cart item quantity (0 deletes the item)."""
    _, owner_key = get_request_identity(request)
    try:
        ok, msg, cart = update_cart_quantity(owner_key, product_id, payload.quantity)
        status = 200 if ok else 400
        return _json_with_visitor({"ok": ok, "message": msg, "cart": cart}, owner_key, status_code=status)
    except ConnectionError as exc:
        return _db_unavailable(f"PATCH /api/cart/items/{product_id}", exc)


@api_router.delete("/cart/items/{product_id}")
def api_delete_cart_item(request: Request, product_id: int) -> JSONResponse:
    """Remove an item from the cart."""
    _, owner_key = get_request_identity(request)
    try:
        cart = remove_from_cart(owner_key, product_id)
        return _json_with_visitor({"ok": True, "message": "Removed from cart.", "cart": cart}, owner_key)
    except ConnectionError as exc:
        return _db_unavailable(f"DELETE /api/cart/items/{product_id}", exc)


@api_router.post("/cart/coupon")
def api_apply_coupon(request: Request, payload: CouponCheckRequest) -> JSONResponse:
    """Evaluate a coupon against the current cart."""
    _, owner_key = get_request_identity(request)
    try:
        cart = get_cart(owner_key, coupon_code=payload.coupon_code)
        return _json_with_visitor({"cart": cart, "coupon": cart["coupon"]}, owner_key)
    except ConnectionError as exc:
        return _db_unavailable("POST /api/cart/coupon", exc)


@api_router.get("/wishlist")
def api_get_wishlist(request: Request) -> JSONResponse:
    """Return saved wishlist items."""
    _, owner_key = get_request_identity(request)
    try:
        wish = get_wishlist(owner_key)
        return _json_with_visitor({"wishlist": wish}, owner_key)
    except ConnectionError as exc:
        return _db_unavailable("GET /api/wishlist", exc)


@api_router.post("/wishlist/items")
def api_add_wishlist_item(request: Request, payload: WishlistAddRequest) -> JSONResponse:
    """Add product to wishlist."""
    _, owner_key = get_request_identity(request)
    try:
        ok, msg, wish = add_to_wishlist(owner_key, payload.product_id)
        status = 200 if ok else 404
        return _json_with_visitor({"ok": ok, "message": msg, "wishlist": wish}, owner_key, status_code=status)
    except ConnectionError as exc:
        return _db_unavailable("POST /api/wishlist/items", exc)


@api_router.delete("/wishlist/items/{product_id}")
def api_delete_wishlist_item(request: Request, product_id: int) -> JSONResponse:
    """Remove product from wishlist."""
    _, owner_key = get_request_identity(request)
    try:
        wish = remove_from_wishlist(owner_key, product_id)
        return _json_with_visitor({"ok": True, "message": "Removed from wishlist.", "wishlist": wish}, owner_key)
    except ConnectionError as exc:
        return _db_unavailable(f"DELETE /api/wishlist/items/{product_id}", exc)


@api_router.post("/wishlist/items/{product_id}/move-to-cart")
def api_move_wishlist_to_cart(request: Request, product_id: int) -> JSONResponse:
    """Move a saved wishlist item into the shopping cart."""
    _, owner_key = get_request_identity(request)
    try:
        ok, msg, cart, wish = move_wishlist_to_cart(owner_key, product_id)
        status = 200 if ok else 400
        return _json_with_visitor(
            {"ok": ok, "message": msg, "cart": cart, "wishlist": wish},
            owner_key,
            status_code=status,
        )
    except ConnectionError as exc:
        return _db_unavailable(f"POST /api/wishlist/items/{product_id}/move-to-cart", exc)


@api_router.post("/auth/login")
def api_auth_login(request: Request, payload: LoginApiRequest) -> JSONResponse:
    """Sign in via JSON API and set signed HttpOnly session cookie."""
    _, prev_owner = get_request_identity(request)
    try:
        user = verify_user(payload.email, payload.password)
        if not user:
            return JSONResponse(status_code=401, content={"detail": "Invalid email or password."})
        merge_guest_data(prev_owner, f"user:{user['id']}")
        resp = JSONResponse(content={"ok": True, "user": user})
        set_session_cookie(resp, int(user["id"]))
        return resp
    except ConnectionError as exc:
        return _db_unavailable("POST /api/auth/login", exc)


@api_router.post("/auth/register")
def api_auth_register(request: Request, payload: RegisterApiRequest) -> JSONResponse:
    """Register a new customer account cleanly via JSON API."""
    _, prev_owner = get_request_identity(request)
    try:
        ok, msg, user = register_user(payload.name, payload.email, payload.password, payload.phone)
        if not ok or not user:
            return JSONResponse(status_code=400, content={"detail": msg})
        merge_guest_data(prev_owner, f"user:{user['id']}")
        resp = JSONResponse(status_code=201, content={"ok": True, "message": msg, "user": user})
        set_session_cookie(resp, int(user["id"]))
        return resp
    except ConnectionError as exc:
        return _db_unavailable("POST /api/auth/register", exc)


@api_router.post("/auth/logout")
def api_auth_logout() -> JSONResponse:
    """Clear active session cookie."""
    resp = JSONResponse(content={"ok": True, "message": "Signed out."})
    clear_session_cookie(resp)
    return resp


@api_router.get("/auth/me")
def api_auth_me(request: Request) -> JSONResponse:
    """Return current logged-in customer profile (or null) without sensitive fields."""
    user_id, _ = get_request_identity(request)
    if user_id is None:
        return JSONResponse(content={"authenticated": False, "user": None})
    try:
        user = get_user_by_id(user_id)
        return JSONResponse(content={"authenticated": bool(user), "user": user})
    except ConnectionError as exc:
        return _db_unavailable("GET /api/auth/me", exc)


@api_router.put("/auth/profile")
def api_auth_update_profile(request: Request, payload: ProfileApiRequest) -> JSONResponse:
    """Update logged-in customer profile."""
    user_id, _ = get_request_identity(request)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Please sign in to update profile.")
    try:
        updated = update_user_profile(
            user_id,
            name=payload.name,
            phone=payload.phone,
            default_address=payload.default_address,
            city=payload.city,
            state=payload.state,
            postal_code=payload.postal_code,
        )
        return JSONResponse(content={"ok": True, "user": updated})
    except ConnectionError as exc:
        return _db_unavailable("PUT /api/auth/profile", exc)


@api_router.get("/orders")
def api_list_orders(request: Request) -> JSONResponse:
    """Return customer/visitor order history."""
    _, owner_key = get_request_identity(request)
    try:
        orders = list_orders(owner_key)
        return _json_with_visitor({"orders": orders, "count": len(orders)}, owner_key)
    except ConnectionError as exc:
        return _db_unavailable("GET /api/orders", exc)


@api_router.post("/orders/checkout")
def api_checkout(request: Request, payload: CheckoutApiRequest) -> JSONResponse:
    """Validate and place a demo order from the current cart."""
    user_id, owner_key = get_request_identity(request)
    try:
        ok, msg, order = create_order(
            owner_key=owner_key,
            user_id=user_id,
            shipping_address={
                "full_name": payload.full_name,
                "email": payload.email,
                "phone": payload.phone,
                "address": payload.address,
                "city": payload.city,
                "state": payload.state,
                "postal_code": payload.postal_code,
            },
            payment_method=payload.payment_method,
            payment_note=payload.payment_note,
            coupon_code=payload.coupon_code,
        )
        if not ok:
            return _json_with_visitor({"ok": False, "detail": msg}, owner_key, status_code=400)
        return _json_with_visitor({"ok": True, "message": msg, "order": order}, owner_key, status_code=201)
    except ConnectionError as exc:
        return _db_unavailable("POST /api/orders/checkout", exc)


@api_router.get("/orders/{order_ref}")
def api_get_order(request: Request, order_ref: str) -> JSONResponse:
    """Fetch full details for one order belonging to current owner."""
    _, owner_key = get_request_identity(request)
    try:
        order = get_order(owner_key, order_ref)
        if not order:
            return JSONResponse(status_code=404, content={"detail": "Order not found"})
        return _json_with_visitor({"order": order}, owner_key)
    except ConnectionError as exc:
        return _db_unavailable(f"GET /api/orders/{order_ref}", exc)


@api_router.post("/orders/{order_ref}/cancel")
def api_cancel_order(request: Request, order_ref: str) -> JSONResponse:
    """Cancel an eligible order and restore inventory."""
    _, owner_key = get_request_identity(request)
    try:
        ok, msg, order = cancel_order(owner_key, order_ref)
        status = 200 if ok else (404 if not order else 400)
        return _json_with_visitor({"ok": ok, "message": msg, "order": order}, owner_key, status_code=status)
    except ConnectionError as exc:
        return _db_unavailable(f"POST /api/orders/{order_ref}/cancel", exc)


@api_router.post("/newsletter")
def api_newsletter(payload: NewsletterRequest) -> JSONResponse:
    """Save a newsletter email subscription in SQLite."""
    if is_active("app_unavailable"):
        return JSONResponse(status_code=503, content={"detail": "Service unavailable"})
    try:
        ok, msg = subscribe_newsletter(payload.email)
        status = 200 if ok else 400
        return JSONResponse(status_code=status, content={"ok": ok, "message": msg})
    except ConnectionError as exc:
        return _db_unavailable("POST /api/newsletter", exc)
