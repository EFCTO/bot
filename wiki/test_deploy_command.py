import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from cogs.wiki_deploy import AUTHORIZED_USER_ID, DEPLOY_COMMAND, WikiDeploy


def context(user=AUTHORIZED_USER_ID, prefix="!", guild=True, bot=False):
    return SimpleNamespace(
        author=SimpleNamespace(id=user, bot=bot),
        guild=object() if guild else None,
        prefix=prefix,
        send=AsyncMock(),
    )


class DeployTests(unittest.IsolatedAsyncioTestCase):
    async def test_denied(self):
        cog = WikiDeploy(None)
        for ctx in (context(user=1), context(prefix="/"), context(guild=False), context(bot=True)):
            with patch("cogs.wiki_deploy.asyncio.create_subprocess_exec", new_callable=AsyncMock) as spawn:
                await cog.deploy_dash.callback(cog, ctx)
                spawn.assert_not_awaited()

    async def test_allowed_fixed_command(self):
        cog = WikiDeploy(None)
        ctx = context()
        with patch("cogs.wiki_deploy.asyncio.create_subprocess_exec", new_callable=AsyncMock) as spawn:
            spawn.return_value.wait = AsyncMock(return_value=0)
            await cog.deploy_dash.callback(cog, ctx)
            self.assertEqual(spawn.await_args.args, DEPLOY_COMMAND)
            self.assertIn("배포 성공", ctx.send.await_args.args[0])

    async def test_failure_not_success(self):
        cog = WikiDeploy(None)
        ctx = context()
        with patch("cogs.wiki_deploy.asyncio.create_subprocess_exec", new_callable=AsyncMock) as spawn:
            spawn.return_value.wait = AsyncMock(return_value=1)
            await cog.deploy_dash.callback(cog, ctx)
            self.assertIn("배포 실패", ctx.send.await_args.args[0])
