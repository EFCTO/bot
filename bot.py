"""
TarakBot - 통합 디스코드 봇
리팩토링된 메인 실행 파일
"""
import asyncio
import logging
import os
from datetime import datetime, timezone, timedelta

import discord
from discord.ext import commands, tasks

# 로컬 임포트
from config import BOT_PREFIX, get_bot_token, KST
from database import data_manager

# 로깅 설정
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)





def deployment_prefix(bot, message):
    # Only this command gains the ! prefix on this legacy fork.
    token = message.content.split(maxsplit=1)
    if token and token[0].casefold() == "!deploy_dash":
        return "!"
    return BOT_PREFIX


class TarakBot(commands.Bot):
    """TarakBot 메인 클래스"""
    
    def __init__(self):
        # 인텐트 설정
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        
        super().__init__(
            command_prefix=deployment_prefix,
            intents=intents,
            help_command=None,
            case_insensitive=True
        )
        
        # 봇 시작 시간
        self.start_time = None
    
    async def setup_hook(self) -> None:
        """봇 초기 설정"""
        logger.info("봇 초기 설정 시작...")
        
        # Cogs 로드
        await self.load_cogs()
        
        # 주기적 작업 시작
        if not self.daily_reset.is_running():
            self.daily_reset.start()
        
        # 슬래시 명령어 동기화
        try:
            synced = await self.tree.sync()
            logger.info(f"✅ {len(synced)}개의 슬래시 명령어가 동기화되었습니다")
        except Exception as e:
            logger.error(f"슬래시 명령어 동기화 실패: {e}")
    
    async def load_cogs(self) -> None:
        """Cogs 로드"""
        cogs = [
            "cogs.leveling",
            "cogs.ranking", 
            "cogs.gifts",
            "cogs.treasure",
            "cogs.battle",
            "cogs.warnings",
            "cogs.events",
            "cogs.wiki_deploy"
        ]
        
        for cog in cogs:
            try:
                await self.load_extension(cog)
                logger.info(f"✅ {cog} 로드 완료")
            except Exception as e:
                logger.error(f"❌ {cog} 로드 실패: {e}")
    
    async def on_ready(self) -> None:
        """봇 준비 완료 이벤트"""
        self.start_time = datetime.now(KST)
        logger.info(f"🚀 {self.user} 준비 완료!")
        logger.info(f"📊 {len(self.guilds)}개 서버에 연결됨")
        
        # 봇 상태 설정
        activity = discord.Game(name="/help | TarakBot v2.0")
        await self.change_presence(activity=activity)
    
    async def on_message(self, message: discord.Message) -> None:
        """메시지 이벤트 처리"""
        # 봇 메시지나 DM 무시
        if message.author.bot or not message.guild:
            return
        
        # 경험치 시스템은 leveling cog에서 처리
        await self.process_commands(message)
    
    async def on_command_error(self, ctx: commands.Context, error: Exception) -> None:
        """명령어 오류 처리"""
        if isinstance(error, commands.CommandNotFound):
            return  # 존재하지 않는 명령어는 무시
        elif isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ 권한이 없습니다.")
        elif isinstance(error, commands.NotOwner):
            await ctx.send("❌ 소유자 전용 명령어입니다.")
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send("❌ 인자가 부족합니다. 명령어 형식을 확인하세요.")
        else:
            logger.error(f"명령어 오류: {error}")
            await ctx.send("❌ 알 수 없는 오류가 발생했습니다.")
    
    @tasks.loop(hours=1)
    async def daily_reset(self) -> None:
        """일일 초기화 작업"""
        now = datetime.now(timezone.utc)
        if now.hour == 0:  # UTC 00:00 (필요시 KST로 조정)
            await data_manager.reset_daily_gifts()
            logger.info("일일 선물 횟수 초기화 완료")
    
    @daily_reset.before_loop
    async def before_daily_reset(self) -> None:
        """일일 초기화 작업 시작 전 대기"""
        await self.wait_until_ready()
    
    async def close(self) -> None:
        """봇 종료 시 정리 작업"""
        logger.info("봇 종료 중...")
        await data_manager.save_data()
        await super().close()


# 봇 인스턴스 생성 및 실행
async def main():
    """메인 실행 함수"""
    bot = TarakBot()
    
    try:
        # 봇 실행
        token = get_bot_token()
        if not token:
            logger.error("봇 토큰이 설정되지 않았습니다!")
            return
        
        await bot.start(token)
    except KeyboardInterrupt:
        logger.info("사용자에 의해 봇이 중단되었습니다.")
    except Exception as e:
        logger.error(f"봇 실행 중 오류 발생: {e}")
    finally:
        await bot.close()


if __name__ == "__main__":
    # 환경변수 파일 로드 시도
    try:
        from dotenv import load_dotenv
        load_dotenv()
        logger.info("환경변수 파일(.env) 로드 완료")
    except ImportError:
        logger.info("python-dotenv가 설치되지 않음. 환경변수 파일 건너뜀")
    
    # 비동기 실행
    asyncio.run(main())