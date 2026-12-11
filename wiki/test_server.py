from aiohttp.test_utils import AioHTTPTestCase

from wiki.server import create_app


class WikiTests(AioHTTPTestCase):
    async def get_application(self):
        return create_app()

    async def test_public_home(self):
        response = await self.client.get("/")
        self.assertEqual(response.status, 200)
        self.assertIn("Tarak Wiki", await response.text())
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])

    async def test_health(self):
        response = await self.client.get("/health")
        self.assertEqual(response.status, 200)
        self.assertEqual(await response.json(), {"service": "Tarak Wiki", "status": "online"})

    async def test_assets(self):
        for path in ("/static/style.css", "/static/wiki.js"):
            response = await self.client.get(path)
            self.assertEqual(response.status, 200)
            self.assertTrue(await response.read())

    async def test_unpublished_paths(self):
        for path in ("/server.py", "/documents/secret.html", "/static/server.py", "/templates/index.html"):
            response = await self.client.get(path)
            self.assertEqual(response.status, 404)

    async def test_no_write_endpoint(self):
        response = await self.client.post("/")
        self.assertEqual(response.status, 405)
