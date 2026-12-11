"""Restricted trigger for the separately provisioned Wiki deployment service."""
import asyncio
import logging

from discord.ext import commands

logger = logging.getLogger(__name__)
AUTHORIZED_USER_ID = 1077917918844694528
DEPLOY_COMMAND = (
    "/usr/bin/sudo", "-n", "/usr/bin/systemctl", "start",
    "tarak-wiki-deploy.service",
)


def authorized(ctx):
    return (
        ctx.author.id == AUTHORIZED_USER_ID
        and not ctx.author.bot
        and ctx.guild is not None
        and ctx.prefix == "!"
    )


class WikiDeploy(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._lock = asyncio.Lock()

    @commands.command(name="deploy_dash", hidden=True, ignore_extra=False)
    async def deploy_dash(self, ctx):
        """Deploy only the Wiki using a fixed, administrator-provisioned unit."""
        if not authorized(ctx):
            await ctx.send("❌ Wiki 배포 권한이 없습니다.")
            return
        if self._lock.locked():
            await ctx.send("⏳ Wiki 배포가 이미 진행 중입니다.")
            return
        async with self._lock:
            await ctx.send("⏳ Wiki 배포를 요청했습니다. 기존 봇과 Dashboard는 재시작하지 않습니다.")
            logger.info("Wiki deploy requested by Discord user %s", ctx.author.id)
            try:
                process = await asyncio.create_subprocess_exec(
                    *DEPLOY_COMMAND,
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                    cwd="/",
                    env={"PATH": "/usr/bin:/bin", "LANG": "C"},
                )
                try:
                    code = await asyncio.wait_for(process.wait(), timeout=960)
                except asyncio.TimeoutError:
                    if process.returncode is None:
                        try:
                            process.kill()
                        except ProcessLookupError:
                            pass
                        await process.wait()
                    await ctx.send("⚠️ 배포 결과 확인 시간이 초과되었습니다. 서버에서 서비스 상태를 확인하세요.")
                    return
                if code == 0:
                    logger.info("Wiki deploy completed")
                    await ctx.send("✅ Wiki 배포 성공 및 내부 헬스체크 통과: https://wiki.tarakbot.xyz/")
                else:
                    logger.warning("Wiki deployment command exited %s", code)
                    await ctx.send("❌ Wiki 배포 실패 또는 서비스 권한 미설정. 서버 관리자가 journalctl -u tarak-wiki-deploy 로그를 확인해야 합니다.")
            except OSError:
                logger.exception("Wiki deployment trigger unavailable")
                await ctx.send("❌ Wiki 배포 서비스를 실행할 수 없습니다. 서버 관리자에게 초기 설정을 요청하세요.")


async def setup(bot):
    await bot.add_cog(WikiDeploy(bot))
