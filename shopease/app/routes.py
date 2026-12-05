"""Web storefront, user account, and SENTINEL monitoring/control routes for ShopEase."""

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.auth import (
    attach_visitor_cookie,
    clear_session_cookie,
    get_request_identity,
    set_session_cookie,
)
from app.catalog_data import CATEGORY_BY_SLUG
from app.database import (
    check_connection,
    create_order,
    get_cart,
    get_category_summaries,
    get_nav_counts,
    get_order,
    get_product,
    get_related_products,
    get_user_by_id,
    get_wishlist,
    list_orders,
    merge_guest_data,
    query_products,
    register_user,
    update_user_profile,
    verify_user,
)
from app.failures import (
    activate_failure,
    deactivate_failure,
    get_failure_states,
    is_active,
    is_valid_failure,
)
from app.logger import get_recent_logs, logger
from app.metrics import metrics_tracker
from app.pages import (
    render_cart_page,
    render_catalog_page,
    render_checkout_page,
    render_error_page,
    render_home_page,
    render_info_page,
    render_login_page,
    render_offers_page,
    render_order_detail_page,
    render_orders_page,
    render_product_detail_page,
    render_profile_page,
    render_register_page,
    render_simulator_page,
    render_wishlist_page,
)
from app.security import require_shopease_control_key

router = APIRouter()


def _parse_float(raw: str | None) -> float | None:
    if raw is None or not raw.strip():
        return None
    try:
        val = float(raw)
        return val if val >= 0 else None
    except ValueError:
        return None


def _html_with_visitor(html: str, owner_key: str, status_code: int = 200) -> HTMLResponse:
    resp = HTMLResponse(content=html, status_code=status_code)
    attach_visitor_cookie(resp, owner_key)
    return resp


def _db_error_page(endpoint: str, detail_msg: str, exc: ConnectionError) -> HTMLResponse:
    logger.error(f"Database error on {endpoint}: {exc}")
    return HTMLResponse(
        content=render_error_page(503, "Database Unavailable", detail_msg),
        status_code=503,
    )


def _nav_context(request: Request) -> tuple[str, dict | None, int, int, set[int]]:
    """Load current identity, user profile, nav badge counts, and wishlist IDs."""
    user_id, owner_key = get_request_identity(request)
    user = get_user_by_id(user_id) if user_id is not None else None
    cart_count, wishlist_count = get_nav_counts(owner_key)
    wishlist_ids = set(get_wishlist(owner_key)["product_ids"])
    return owner_key, user, cart_count, wishlist_count, wishlist_ids


@router.get("/", response_class=HTMLResponse)
def home_page(request: Request) -> HTMLResponse:
    """Render the upgraded ShopEase storefront homepage."""
    try:
        owner_key, user, cart_count, wishlist_count, wishlist_ids = _nav_context(request)
        categories = get_category_summaries()
        featured = query_products(featured_only=True, sort_by="popularity")
        bestsellers = query_products(bestseller_only=True, sort_by="popularity")
        new_arrivals = query_products(new_arrival_only=True, sort_by="newest")
        deals = query_products(discounted_only=True, sort_by="discount")
        recommended = query_products(in_stock_only=True, sort_by="rating")
        html = render_home_page(
            categories=categories,
            featured=featured,
            bestsellers=bestsellers,
            new_arrivals=new_arrivals,
            deals=deals,
            recommended=recommended,
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
            wishlist_ids=wishlist_ids,
        )
        return _html_with_visitor(html, owner_key)
    except ConnectionError as exc:
        return _db_error_page(
            "GET /",
            "Could not load storefront homepage because the database connection failed.",
            exc,
        )


@router.get("/products", response_class=HTMLResponse)
def products_page(
    request: Request,
    q: str = Query(default=""),
    category: str = Query(default=""),
    min_price: str = Query(default=""),
    max_price: str = Query(default=""),
    min_rating: str = Query(default=""),
    in_stock: bool = Query(default=False),
    discounted: bool = Query(default=False),
    sort: str = Query(default="popularity"),
) -> HTMLResponse:
    """Display filtered and sorted product catalog."""
    try:
        owner_key, user, cart_count, wishlist_count, wishlist_ids = _nav_context(request)
        products = query_products(
            category_slug=category or None,
            q=q or None,
            min_price=_parse_float(min_price),
            max_price=_parse_float(max_price),
            min_rating=_parse_float(min_rating),
            in_stock_only=in_stock,
            discounted_only=discounted,
            sort_by=sort,
        )
        html = render_catalog_page(
            products,
            category_slug=category,
            q=q,
            min_price=min_price,
            max_price=max_price,
            min_rating=min_rating,
            in_stock_only=in_stock,
            discounted_only=discounted,
            sort_by=sort,
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
            wishlist_ids=wishlist_ids,
        )
        return _html_with_visitor(html, owner_key)
    except ConnectionError as exc:
        return _db_error_page(
            "GET /products",
            "Could not load products because the database connection failed.",
            exc,
        )


@router.get("/category/{category_slug}", response_class=HTMLResponse)
def category_page(
    request: Request,
    category_slug: str,
    q: str = Query(default=""),
    min_price: str = Query(default=""),
    max_price: str = Query(default=""),
    min_rating: str = Query(default=""),
    in_stock: bool = Query(default=False),
    discounted: bool = Query(default=False),
    sort: str = Query(default="popularity"),
) -> HTMLResponse:
    """Display dedicated shopping category product listing."""
    if category_slug not in CATEGORY_BY_SLUG:
        return HTMLResponse(
            content=render_error_page(404, "Category Not Found", f"Unknown category '{category_slug}'."),
            status_code=404,
        )
    try:
        owner_key, user, cart_count, wishlist_count, wishlist_ids = _nav_context(request)
        products = query_products(
            category_slug=category_slug,
            q=q or None,
            min_price=_parse_float(min_price),
            max_price=_parse_float(max_price),
            min_rating=_parse_float(min_rating),
            in_stock_only=in_stock,
            discounted_only=discounted,
            sort_by=sort,
        )
        html = render_catalog_page(
            products,
            category_slug=category_slug,
            q=q,
            min_price=min_price,
            max_price=max_price,
            min_rating=min_rating,
            in_stock_only=in_stock,
            discounted_only=discounted,
            sort_by=sort,
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
            wishlist_ids=wishlist_ids,
        )
        return _html_with_visitor(html, owner_key)
    except ConnectionError as exc:
        return _db_error_page(
            f"GET /category/{category_slug}",
            "Could not load category products because the database connection failed.",
            exc,
        )


@router.get("/product/{product_id}", response_class=HTMLResponse)
def product_detail_page(request: Request, product_id: int) -> HTMLResponse:
    """Render an individual product details page."""
    try:
        owner_key, user, cart_count, wishlist_count, wishlist_ids = _nav_context(request)
        product = get_product(product_id)
        if not product:
            return HTMLResponse(
                content=render_error_page(404, "Product Not Found", "This product is no longer available."),
                status_code=404,
            )
        related = get_related_products(product_id, product["category_slug"], limit=4)
        html = render_product_detail_page(
            product,
            related,
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
            wishlist_ids=wishlist_ids,
        )
        return _html_with_visitor(html, owner_key)
    except ConnectionError as exc:
        return _db_error_page(
            f"GET /product/{product_id}",
            "Could not load product details because the database connection failed.",
            exc,
        )


@router.get("/cart", response_class=HTMLResponse)
def cart_page(request: Request, coupon: str = Query(default="")) -> HTMLResponse:
    """Render persistent shopping cart page."""
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
        cart = get_cart(owner_key, coupon_code=coupon or None)
        html = render_cart_page(
            cart,
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
        )
        return _html_with_visitor(html, owner_key)
    except ConnectionError as exc:
        return _db_error_page(
            "GET /cart",
            "Could not load your cart because the database connection failed.",
            exc,
        )


@router.get("/wishlist", response_class=HTMLResponse)
def wishlist_page(request: Request) -> HTMLResponse:
    """Render saved wishlist page."""
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
        wishlist = get_wishlist(owner_key)
        html = render_wishlist_page(
            wishlist,
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
        )
        return _html_with_visitor(html, owner_key)
    except ConnectionError as exc:
        return _db_error_page(
            "GET /wishlist",
            "Could not load your wishlist because the database connection failed.",
            exc,
        )


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> HTMLResponse:
    """Display login page."""
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
    except ConnectionError:
        owner_key, user, cart_count, wishlist_count = "guest:tmp", None, 0, 0
    return _html_with_visitor(
        render_login_page(user=user, cart_count=cart_count, wishlist_count=wishlist_count),
        owner_key,
    )


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
) -> HTMLResponse:
    """Process customer login against SQLite users table and set signed cookie."""
    _, prev_owner = get_request_identity(request)
    try:
        user = verify_user(email, password)
    except ConnectionError as exc:
        return _db_error_page(
            "POST /login",
            "Login failed because the database connection could not be established.",
            exc,
        )

    if not user:
        logger.warning(f"Failed login attempt for email: {email}")
        return HTMLResponse(
            content=render_login_page(
                message="Invalid email or password. Try demo@shopease.com / demo123.",
                is_error=True,
            ),
            status_code=401,
        )

    user_owner = f"user:{user['id']}"
    merge_guest_data(prev_owner, user_owner)
    cart_count, wishlist_count = get_nav_counts(user_owner)
    logger.info(f"Login succeeded for {user['email']}")
    resp = HTMLResponse(
        content=render_login_page(
            message="Login successful!",
            is_error=False,
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
        )
    )
    set_session_cookie(resp, int(user["id"]))
    return resp


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request) -> HTMLResponse:
    """Render registration page."""
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
    except ConnectionError:
        owner_key, user, cart_count, wishlist_count = "guest:tmp", None, 0, 0
    return _html_with_visitor(
        render_register_page(user=user, cart_count=cart_count, wishlist_count=wishlist_count),
        owner_key,
    )


@router.post("/register", response_class=HTMLResponse)
def register_submit(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    phone: str = Form(default=""),
) -> HTMLResponse:
    """Create customer account, merge guest cart/wishlist, and sign in."""
    if password != confirm_password:
        return HTMLResponse(
            content=render_register_page(message="Passwords do not match.", is_error=True),
            status_code=400,
        )
    _, prev_owner = get_request_identity(request)
    try:
        ok, msg, user = register_user(name, email, password, phone)
    except ConnectionError as exc:
        return _db_error_page(
            "POST /register",
            "Registration failed because the database connection could not be established.",
            exc,
        )
    if not ok or not user:
        return HTMLResponse(
            content=render_register_page(message=msg, is_error=True),
            status_code=400,
        )
    user_owner = f"user:{user['id']}"
    merge_guest_data(prev_owner, user_owner)
    cart_count, wishlist_count = get_nav_counts(user_owner)
    logger.info(f"New customer registered: {user['email']}")
    resp = HTMLResponse(
        content=render_profile_page(
            user,
            message="Welcome to ShopEase! Your account has been created.",
            cart_count=cart_count,
            wishlist_count=wishlist_count,
        )
    )
    set_session_cookie(resp, int(user["id"]))
    return resp


@router.get("/logout")
@router.post("/logout")
def logout_submit() -> RedirectResponse:
    """Clear session cookie and redirect cleanly."""
    resp = RedirectResponse(url="/login", status_code=303)
    clear_session_cookie(resp)
    return resp


@router.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request) -> HTMLResponse:
    """Render authenticated customer profile page."""
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
    except ConnectionError as exc:
        return _db_error_page(
            "GET /profile",
            "Could not load profile because the database connection failed.",
            exc,
        )
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    return _html_with_visitor(
        render_profile_page(user, cart_count=cart_count, wishlist_count=wishlist_count),
        owner_key,
    )


@router.post("/profile", response_class=HTMLResponse)
def profile_submit(
    request: Request,
    name: str = Form(...),
    phone: str = Form(default=""),
    default_address: str = Form(default=""),
    city: str = Form(default=""),
    state: str = Form(default=""),
    postal_code: str = Form(default=""),
) -> HTMLResponse:
    """Save customer profile updates to SQLite."""
    user_id, _ = get_request_identity(request)
    if user_id is None:
        return RedirectResponse(url="/login", status_code=303)
    try:
        updated = update_user_profile(
            user_id,
            name=name,
            phone=phone,
            default_address=default_address,
            city=city,
            state=state,
            postal_code=postal_code,
        )
        cart_count, wishlist_count = get_nav_counts(f"user:{user_id}")
        return HTMLResponse(
            content=render_profile_page(
                updated,
                message="Profile and default delivery address saved.",
                cart_count=cart_count,
                wishlist_count=wishlist_count,
            )
        )
    except ConnectionError as exc:
        return _db_error_page(
            "POST /profile",
            "Could not update profile because the database connection failed.",
            exc,
        )


@router.get("/checkout", response_class=HTMLResponse)
def checkout_page(
    request: Request, coupon: str = Query(default=""), confirmed: str = Query(default="")
) -> HTMLResponse:
    """Render multi-step Demo Checkout or confirmed order summary."""
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
        confirmed_order = get_order(owner_key, confirmed) if confirmed else None
        cart = get_cart(owner_key, coupon_code=coupon or None)
        return _html_with_visitor(
            render_checkout_page(
                cart,
                user=user,
                confirmed_order=confirmed_order,
                cart_count=cart_count,
                wishlist_count=wishlist_count,
            ),
            owner_key,
        )
    except ConnectionError as exc:
        return _db_error_page(
            "GET /checkout",
            "Could not open checkout because the database connection failed.",
            exc,
        )


@router.post("/checkout", response_class=HTMLResponse)
def checkout_submit(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    address: str = Form(...),
    city: str = Form(...),
    state: str = Form(...),
    postal_code: str = Form(...),
    payment_method: str = Form(...),
    payment_note: str = Form(default=""),
    coupon_code: str = Form(default=""),
) -> HTMLResponse:
    """Validate and place a demo checkout order in SQLite."""
    user_id, owner_key = get_request_identity(request)
    try:
        ok, msg, order = create_order(
            owner_key=owner_key,
            user_id=user_id,
            shipping_address={
                "full_name": full_name,
                "email": email,
                "phone": phone,
                "address": address,
                "city": city,
                "state": state,
                "postal_code": postal_code,
            },
            payment_method=payment_method,
            payment_note=payment_note,
            coupon_code=coupon_code,
        )
        user = get_user_by_id(user_id) if user_id is not None else None
        cart_count, wishlist_count = get_nav_counts(owner_key)
        if not ok or not order:
            cart = get_cart(owner_key, coupon_code=coupon_code or None)
            return _html_with_visitor(
                render_checkout_page(
                    cart,
                    user=user,
                    error_message=msg,
                    cart_count=cart_count,
                    wishlist_count=wishlist_count,
                ),
                owner_key,
                status_code=400,
            )

        logger.info(f"Demo order confirmed: {order['order_number']}")
        return _html_with_visitor(
            render_checkout_page(
                {"items": []},
                user=user,
                confirmed_order=order,
                cart_count=cart_count,
                wishlist_count=wishlist_count,
            ),
            owner_key,
        )
    except ConnectionError as exc:
        return _db_error_page(
            "POST /checkout",
            "Checkout failed because the database connection could not be established.",
            exc,
        )


@router.get("/orders", response_class=HTMLResponse)
def orders_page(request: Request) -> HTMLResponse:
    """Render My Orders history."""
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
        orders = list_orders(owner_key)
        notice = (
            ""
            if user
            else "Tip: Sign in as demo@shopease.com (or place an order via Checkout) to view sample and placed orders."
        )
        return _html_with_visitor(
            render_orders_page(
                orders,
                user=user,
                notice=notice,
                cart_count=cart_count,
                wishlist_count=wishlist_count,
            ),
            owner_key,
        )
    except ConnectionError as exc:
        return _db_error_page(
            "GET /orders",
            "Could not load orders because the database connection failed.",
            exc,
        )


@router.get("/orders/{order_ref}", response_class=HTMLResponse)
def order_detail_page(request: Request, order_ref: str) -> HTMLResponse:
    """Render individual order detail view."""
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
        order = get_order(owner_key, order_ref)
        if not order:
            return HTMLResponse(
                content=render_error_page(404, "Order Not Found", f"Order '{order_ref}' was not found."),
                status_code=404,
            )
        return _html_with_visitor(
            render_order_detail_page(
                order,
                user=user,
                cart_count=cart_count,
                wishlist_count=wishlist_count,
            ),
            owner_key,
        )
    except ConnectionError as exc:
        return _db_error_page(
            f"GET /orders/{order_ref}",
            "Could not load order details because the database connection failed.",
            exc,
        )


@router.get("/offers", response_class=HTMLResponse)
def offers_page(request: Request) -> HTMLResponse:
    """Render dedicated Offers, Deals & Coupons page."""
    try:
        owner_key, user, cart_count, wishlist_count, wishlist_ids = _nav_context(request)
        deals = query_products(discounted_only=True, sort_by="discount")
        categories = get_category_summaries()
        return _html_with_visitor(
            render_offers_page(
                deals,
                categories,
                user=user,
                cart_count=cart_count,
                wishlist_count=wishlist_count,
                wishlist_ids=wishlist_ids,
            ),
            owner_key,
        )
    except ConnectionError as exc:
        return _db_error_page(
            "GET /offers",
            "Could not load offers because the database connection failed.",
            exc,
        )


@router.get("/about", response_class=HTMLResponse)
@router.get("/contact", response_class=HTMLResponse)
@router.get("/faq", response_class=HTMLResponse)
@router.get("/shipping", response_class=HTMLResponse)
@router.get("/returns", response_class=HTMLResponse)
@router.get("/privacy", response_class=HTMLResponse)
@router.get("/terms", response_class=HTMLResponse)
def help_info_page(request: Request) -> HTMLResponse:
    """Render Help & Information pages cleanly."""
    topic = request.url.path.strip("/") or "about"
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
    except ConnectionError:
        owner_key, user, cart_count, wishlist_count = "guest:tmp", None, 0, 0
    return _html_with_visitor(
        render_info_page(topic, user=user, cart_count=cart_count, wishlist_count=wishlist_count),
        owner_key,
    )


@router.post("/contact", response_class=HTMLResponse)
def contact_submit(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    message: str = Form(...),
) -> HTMLResponse:
    """Handle Contact Us demo form submission safely."""
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
    except ConnectionError:
        owner_key, user, cart_count, wishlist_count = "guest:tmp", None, 0, 0
    logger.info(f"Contact support message submitted by {name.strip()} ({email.strip()})")
    return _html_with_visitor(
        render_info_page(
            "contact",
            contact_message=f"Thank you, {name.strip()}! Your demo support message has been logged.",
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
        ),
        owner_key,
    )


# ==============================================================================
# SENTINEL AIOps Monitoring & Authenticated Failure Control Endpoints (Preserved)
# ==============================================================================


@router.get("/simulator", response_class=HTMLResponse)
def simulator_page(request: Request) -> HTMLResponse:
    """Render strictly read-only failure simulation status page."""
    try:
        owner_key, user, cart_count, wishlist_count, _ = _nav_context(request)
    except ConnectionError:
        owner_key, user, cart_count, wishlist_count = "guest:tmp", None, 0, 0
    return _html_with_visitor(
        render_simulator_page(
            get_failure_states(),
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
        ),
        owner_key,
    )


@router.post(
    "/simulator/{failure_name}/activate",
    dependencies=[Depends(require_shopease_control_key)],
)
def simulator_activate(failure_name: str) -> RedirectResponse:
    """Activate a failure simulation (authenticated via X-ShopEase-Key)."""
    if not activate_failure(failure_name):
        raise HTTPException(status_code=404, detail=f"Unknown failure: {failure_name}")
    return RedirectResponse(url="/simulator", status_code=303)


@router.post(
    "/simulator/{failure_name}/deactivate",
    dependencies=[Depends(require_shopease_control_key)],
)
def simulator_deactivate(failure_name: str) -> RedirectResponse:
    """Deactivate a failure simulation (authenticated via X-ShopEase-Key)."""
    if not deactivate_failure(failure_name):
        raise HTTPException(status_code=404, detail=f"Unknown failure: {failure_name}")
    return RedirectResponse(url="/simulator", status_code=303)


@router.get("/health")
def health_check() -> JSONResponse:
    """Expose application and database health to SENTINEL."""
    failure_states = get_failure_states()

    if is_active("app_unavailable"):
        logger.error("Health check failed (503): application unavailable simulation is active")
        return JSONResponse(
            status_code=503,
            content={
                "status": "unavailable",
                "service": "ShopEase",
                "database": "unknown",
                "detail": "Simulated application unavailability",
                "active_failures": failure_states,
            },
        )

    try:
        check_connection()
    except ConnectionError as exc:
        logger.error(f"Health check failed (503): {exc}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "service": "ShopEase",
                "database": "disconnected",
                "detail": str(exc),
                "active_failures": failure_states,
            },
        )

    snapshot = metrics_tracker.snapshot(failure_states)
    return JSONResponse(
        status_code=200,
        content={
            "status": snapshot["status"],
            "service": "ShopEase",
            "database": "connected",
            "active_failures": failure_states,
        },
    )


@router.get("/metrics")
def get_metrics() -> dict:
    """Expose application metrics to SENTINEL."""
    return metrics_tracker.snapshot(get_failure_states())


@router.get("/logs")
def get_logs(
    level: str | None = Query(default=None, description="Optional filter such as ERROR or WARNING"),
    limit: int = Query(default=50, ge=1, le=100),
) -> dict:
    """Expose recent application logs and errors to SENTINEL."""
    logs = get_recent_logs(level=level, limit=limit)
    return {
        "service": "ShopEase",
        "count": len(logs),
        "logs": logs,
    }


@router.get("/api/failures")
def list_failures() -> dict[str, bool]:
    """Return current failure simulation states as JSON."""
    return get_failure_states()


@router.post(
    "/api/failures/{failure_name}/activate",
    dependencies=[Depends(require_shopease_control_key)],
)
def api_activate_failure(failure_name: str) -> dict[str, object]:
    """Activate a failure simulation via API (authenticated via X-ShopEase-Key)."""
    if not is_valid_failure(failure_name):
        raise HTTPException(status_code=404, detail=f"Unknown failure: {failure_name}")
    activate_failure(failure_name)
    return {"failure": failure_name, "active": True, "states": get_failure_states()}


@router.post(
    "/api/failures/{failure_name}/deactivate",
    dependencies=[Depends(require_shopease_control_key)],
)
def api_deactivate_failure(failure_name: str) -> dict[str, object]:
    """Deactivate a failure simulation via API (authenticated via X-ShopEase-Key)."""
    if not is_valid_failure(failure_name):
        raise HTTPException(status_code=404, detail=f"Unknown failure: {failure_name}")
    deactivate_failure(failure_name)
    return {"failure": failure_name, "active": False, "states": get_failure_states()}
