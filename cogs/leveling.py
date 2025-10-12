"""
레벨링 및 경험치 시스템 Cog
- 메시지 기반 XP 획득
- 레벨업 처리 및 알림
- 레벨 조회, 설정, 조정
"""

import discord
from discord.ext import commands, tasks
from discord import app_commands
import time
import math
from datetime import datetime, timezone, timedelta

from config import Config
from database.data_manager import DataManager
from utils.decorators import is_owner
from utils.helpers import ensure_user


class Leveling(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data_manager = DataManager()
        self.cooldowns = {}  # user_id: last_xp_time
        
    async def cog_load(self):
        """Cog 로드 시 실행"""
        if not self.reset_daily_gifts.is_running():
            self.reset_daily_gifts.start()

    def calculate_message_xp(self, content: str) -> int:
        """메시지 내용을 기반으로 XP 계산"""
        length = len(content)
        if length < 15:
            xp = length // 2
        elif length < 20:
            xp = (length - 10) * 2
        else:
            xp = (length - 15) ** 2
        return min(xp, 100)

    def calculate_next_xp_for_level(self, level: int) -> int:
        """다음 레벨까지 필요한 XP 계산"""
        if level <= 30:
            return level**2 + level*100
        else:
            prev = 30**2 + 30*100
            for l in range(31, level+1):
                prev += (l-30)**2 * 10
            return prev

    def total_xp_for_user(self, user_data: dict) -> int:
        """유저의 총 누적 XP 계산 (레벨 포함)"""
        level = user_data.get("level", 1)
        current_xp = user_data.get("xp", 0)
        
        total = 0
        for l in range(1, level):
            total += self.calculate_next_xp_for_level(l)
        total += current_xp
        return total

    async def add_xp(self, user_id: str, amount: int, guild: discord.Guild = None) -> bool:
        """XP 추가 및 레벨업 처리"""
        data = await self.data_manager.get_data()
        ensure_user(user_id, data)
        user_data = data["users"][user_id]
        
        # XP 누적 (음수 입력 시 0 이하로 내려가지 않도록 보정)
        user_data["xp"] += amount
        if user_data["xp"] < 0:
            user_data["xp"] = 0
        
        # 주간 XP는 양수 보상만 누적
        if amount > 0:
            user_data["weekly_xp"] = user_data.get("weekly_xp", 0) + amount
        
        # XP 히스토리 기록
        await self.append_xp_history(user_id, amount)
        
        leveled_up = False
        # 레벨업 체크
        while user_data["xp"] >= self.calculate_next_xp_for_level(user_data["level"]):
            needed_xp = self.calculate_next_xp_for_level(user_data["level"])
            user_data["xp"] -= needed_xp
            user_data["level"] += 1
            leveled_up = True
        
        await self.data_manager.save_data()
        
        # 랭킹 역할 업데이트 (비동기로 처리)
        if guild and leveled_up:
            ranking_cog = self.bot.get_cog('Ranking')
            if ranking_cog:
                self.bot.loop.create_task(ranking_cog.update_ranking_roles(guild))
        
        return leveled_up

    async def append_xp_history(self, user_id: str, amount: int):
        """XP 히스토리 기록"""
        data = await self.data_manager.get_data()
        ensure_user(user_id, data)
        
        if "xp_history" not in data:
            data["xp_history"] = {}
        if user_id not in data["xp_history"]:
            data["xp_history"][user_id] = []
        
        # 한국 시간으로 기록
        kst = timezone(timedelta(hours=9))
        now = datetime.now(kst).strftime("%Y-%m-%d %H:%M:%S")
        entry = {"amount": amount, "time": now}
        data["xp_history"][user_id].append(entry)
        
        # 히스토리 제한 (최대 2000개)
        if len(data["xp_history"][user_id]) > 2000:
            data["xp_history"][user_id] = data["xp_history"][user_id][-2000:]
        
        # 사용자 개별 히스토리에도 반영
        user_history = data["users"][user_id].setdefault("xp_history", [])
        user_history.append(entry)
        limit = getattr(Config, "XP_HISTORY_LIMIT", 2000)
        if len(user_history) > limit:
            data["users"][user_id]["xp_history"] = user_history[-limit:]

    @commands.Cog.listener()
    async def on_message(self, message):
        """메시지 기반 XP 획득"""
        if message.author.bot or not message.guild:
            return
        
        uid = str(message.author.id)
        guild_id = str(message.guild.id)
        now = int(time.time())
        
        # 쿨다운 체크
        if uid in self.cooldowns and now - self.cooldowns[uid] < Config.XP_COOLDOWN:
            return
            
        # XP 계산 및 추가
        xp_gain = self.calculate_message_xp(message.content)
        leveled_up = await self.add_xp(uid, xp_gain, guild=message.guild)
        
        # 쿨다운 업데이트
        self.cooldowns[uid] = now
        
        
        # 레벨업 알림
        if leveled_up:
            await self.send_levelup_notification(message, uid, guild_id)

    async def send_levelup_notification(self, message, user_id: str, guild_id: str):
        """레벨업 알림 전송"""
        data = await self.data_manager.get_data()
        user_level = data["users"][user_id]["level"]
        
        # 레벨업 로그 채널 확인
        log_channel_id = data.get("guilds", {}).get(guild_id, {}).get("levelup_log_channel")
        channel_to_send = (
            message.guild.get_channel(log_channel_id) 
            if log_channel_id 
            else message.channel
        )
        
        if channel_to_send:
            await channel_to_send.send(
                f"{message.author.mention} 님이 레벨업! 현재 레벨: {user_level}"
            )

    @app_commands.command(name="렙업로그채널설정")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(channel="레벨업 로그를 남길 채널")
    async def set_levelup_channel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        """레벨업 로그 채널 설정"""
        guild_id = str(interaction.guild.id)
        data = await self.data_manager.get_data()
        
        if "guilds" not in data:
            data["guilds"] = {}
        if guild_id not in data["guilds"]:
            data["guilds"][guild_id] = {}
            
        data["guilds"][guild_id]["levelup_log_channel"] = channel.id
        await self.data_manager.save_data()
        
        await interaction.response.send_message(
            f"✅ 레벨업 로그 채널이 {channel.mention} 으로 설정되었습니다."
        )

    @app_commands.command(name="레벨조회")
    @app_commands.describe(member="조회할 유저 (선택)")
    async def level_check(self, interaction: discord.Interaction, member: discord.Member = None):
        """레벨, XP, 랭킹 조회"""
        member = member or interaction.user
        uid = str(member.id)
        data = await self.data_manager.get_data()
        ensure_user(uid, data)
        
        user_level = data["users"][uid]["level"]
        user_xp = data["users"][uid]["xp"]
        xp_for_next = self.calculate_next_xp_for_level(user_level)
        total_user_xp = self.total_xp_for_user(data["users"][uid])
        
        # 전체 유저 랭킹 계산
        ranking_list = sorted(
            [(u_id, self.total_xp_for_user(u_data)) for u_id, u_data in data["users"].items()],
            key=lambda x: x[1],
            reverse=True
        )
        
        rank_index = next((i for i, (u_id, _) in enumerate(ranking_list) if u_id == uid), None)
        rank = rank_index + 1 if rank_index is not None else 0
        
        # 다음 랭커와의 XP 차이
        if rank_index is not None and rank_index > 0:
            next_xp = ranking_list[rank_index - 1][1]
            xp_gap = next_xp - total_user_xp
            next_info = f"{xp_gap} XP 차이로 {rank-1}위"
        else:
            next_info = "현재 1위"
            
        # 임베드 생성
        embed = discord.Embed(
            title=f"{member.display_name} | 레벨 {user_level}",
            description=f"다음 레벨까지: {xp_for_next - user_xp} XP",
            color=discord.Color.blue()
        )
        embed.add_field(name="현재 XP", value=f"{user_xp} / {xp_for_next}", inline=True)
        embed.add_field(name="총 XP", value=str(total_user_xp), inline=True)
        embed.add_field(name="랭킹", value=f"{rank}위", inline=False)
        embed.add_field(name="다음 랭커와 차이", value=next_info, inline=False)
        
        if member.avatar:
            embed.set_thumbnail(url=member.avatar.url)
            
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="레벨조정")
    @is_owner()
    @app_commands.describe(member="대상 유저", delta="레벨 변화량 (+/-)")
    async def level_adjust(self, interaction: discord.Interaction, member: discord.Member, delta: int):
        """레벨 조정 (관리자 전용)"""
        uid = str(member.id)
        data = await self.data_manager.get_data()
        ensure_user(uid, data)
        
        if delta >= 0:
            data["users"][uid]["level"] += delta
        else:
            data["users"][uid]["level"] = max(1, data["users"][uid]["level"] + delta)
            
        await self.data_manager.save_data()
        
        await interaction.response.send_message(
            f"✅ {member.mention}의 레벨을 {data['users'][uid]['level']}로 조정했습니다"
        )
        
        # 랭킹 역할 업데이트
        ranking_cog = self.bot.get_cog('Ranking')
        if ranking_cog:
            await ranking_cog.update_ranking_roles(interaction.guild)

    @app_commands.command(name="레벨설정")
    @is_owner()
    @app_commands.describe(member="대상 유저", level="설정할 레벨")
    async def level_set(self, interaction: discord.Interaction, member: discord.Member, level: int):
        """레벨 설정 (관리자 전용)"""
        uid = str(member.id)
        data = await self.data_manager.get_data()
        ensure_user(uid, data)
        
        data["users"][uid]["level"] = max(1, level)
        data["users"][uid]["xp"] = 0  # XP 초기화
        
        await self.data_manager.save_data()
        
        await interaction.response.send_message(
            f"✅ {member.mention}의 레벨을 {level}로 설정했습니다"
        )
        
        # 랭킹 역할 업데이트
        ranking_cog = self.bot.get_cog('Ranking')
        if ranking_cog:
            await ranking_cog.update_ranking_roles(interaction.guild)

    @tasks.loop(minutes=60)
    async def reset_daily_gifts(self):
        """매일 자정에 일일 선물 횟수 초기화"""
        now = datetime.utcnow()
        if now.hour == 0:  # UTC 00시
            data = await self.data_manager.get_data()
            for uid in data.get("users", {}):
                data["users"][uid]["gifts_today"] = 0
            await self.data_manager.save_data()

    @reset_daily_gifts.before_loop
    async def before_reset(self):
        """루프 시작 전 봇 준비 대기"""
        await self.bot.wait_until_ready()


async def setup(bot):
    """Cog 설정 함수"""
    await bot.add_cog(Leveling(bot))
