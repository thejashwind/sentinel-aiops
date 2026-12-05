"""Web and API routes for ShopEase."""

from fastapi import APIRouter, Depends, Form, HTTPException, Query
from app.security import require_shopease_control_key
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.database import check_connection, list_products, verify_user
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
    render_error_page,
    render_home_page,
    render_login_page,
    render_products_page,
    render_simulator_page,
)

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def home_page() -> HTMLResponse:
    """Render the ShopEase home page."""
    return HTMLResponse(content=render_home_page())


@router.get("/products", response_class=HTMLResponse)
def products_page() -> HTMLResponse:
    """Display products from SQLite, handling database failure gracefully."""
    try:
        products = list_products()
    except ConnectionError as exc:
        logger.error(f"Database error on GET /products: {exc}")
        return HTMLResponse(
            content=render_error_page(
                503,
                "Database Unavailable",
                "Could not load products because the database connection failed.",
            ),
            status_code=503,
        )
    return HTMLResponse(content=render_products_page(products))


@router.get("/api/products")
def products_api() -> JSONResponse:
    """Return products as JSON."""
    try:
        products = list_products()
    except ConnectionError as exc:
        logger.error(f"Database error on GET /api/products: {exc}")
        return JSONResponse(
            status_code=503,
            content={"detail": "Database connection failed", "products": []},
        )
    return JSONResponse(content={"products": products})


@router.get("/login", response_class=HTMLResponse)
def login_page() -> HTMLResponse:
    """Display the simulated login form."""
    return HTMLResponse(content=render_login_page())


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    email: str = Form(...),
    password: str = Form(...),
) -> HTMLResponse:
    """Process simulated login against the SQLite users table."""
    try:
        user = verify_user(email, password)
    except ConnectionError as exc:
        logger.error(f"Database error on POST /login: {exc}")
        return HTMLResponse(
            content=render_error_page(
                503,
                "Database Unavailable",
                "Login failed because the database connection could not be established.",
            ),
            status_code=503,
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

    logger.info(f"Simulated login succeeded for {user['email']}")
    return HTMLResponse(
        content=render_login_page(
            message="Login successful!",
            is_error=False,
            user=user,
        )
    )


@router.get("/simulator", response_class=HTMLResponse)
def simulator_page() -> HTMLResponse:
    """Render the failure simulation control panel."""
    return HTMLResponse(content=render_simulator_page(get_failure_states()))


@router.post("/simulator/{failure_name}/activate",dependencies=[Depends(require_shopease_control_key)],)
def simulator_activate(failure_name: str) -> RedirectResponse:
    """Activate a failure from the HTML simulator and redirect back."""
    if not activate_failure(failure_name):
        raise HTTPException(status_code=404, detail=f"Unknown failure: {failure_name}")
    return RedirectResponse(url="/simulator", status_code=303)


@router.post(
    "/simulator/{failure_name}/deactivate",
    dependencies=[Depends(require_shopease_control_key)],
)
def simulator_deactivate(failure_name: str) -> RedirectResponse:
    """Deactivate a failure from the HTML simulator and redirect back."""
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


@router.post("/api/failures/{failure_name}/activate",dependencies=[Depends(require_shopease_control_key)],)
def api_activate_failure(failure_name: str) -> dict[str, object]:
    """Activate a failure simulation via API."""
    if not is_valid_failure(failure_name):
        raise HTTPException(status_code=404, detail=f"Unknown failure: {failure_name}")
    activate_failure(failure_name)
    return {"failure": failure_name, "active": True, "states": get_failure_states()}


@router.post("/api/failures/{failure_name}/deactivate",dependencies=[Depends(require_shopease_control_key)],)
def api_deactivate_failure(failure_name: str) -> dict[str, object]:
    """Deactivate a failure simulation via API."""
    if not is_valid_failure(failure_name):
        raise HTTPException(status_code=404, detail=f"Unknown failure: {failure_name}")
    deactivate_failure(failure_name)
    return {"failure": failure_name, "active": False, "states": get_failure_states()}
