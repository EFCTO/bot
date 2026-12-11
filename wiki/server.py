"""Standalone, read-only Tarak Wiki development server."""
from pathlib import Path

from aiohttp import web

BASE_DIR = Path(__file__).resolve().parent


async def index(request):
    return web.FileResponse(BASE_DIR / "templates" / "index.html")


async def health(request):
    return web.json_response({"service": "Tarak Wiki", "status": "online"})


async def stylesheet(request):
    return web.FileResponse(BASE_DIR / "static" / "style.css")


async def script(request):
    return web.FileResponse(BASE_DIR / "static" / "wiki.js")


@web.middleware
async def security_headers(request, handler):
    response = await handler(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self'; "
        "connect-src 'self'; img-src 'self'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'none'"
    )
    return response


def create_app():
    app = web.Application(middlewares=[security_headers])
    app.router.add_get("/", index)
    app.router.add_get("/health", health)
    # Explicitly expose only public assets, not the source or document folders.
    app.router.add_get("/static/style.css", stylesheet)
    app.router.add_get("/static/wiki.js", script)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host="127.0.0.1", port=8095)
