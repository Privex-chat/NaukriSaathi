"""Admin package — dashboard routes and templates."""

from admin.routes import router as admin_router, init_admin

__all__ = ["admin_router", "init_admin"]