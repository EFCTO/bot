import discord
from discord import app_commands
from discord.ext import commands, tasks
import time
from datetime import datetime, timezone, timedelta

from utils.helpers import format_time, ensure_user, calculate_message_xp
from database.data_manager import data_manager
from config import Config
from utils.decorators import is_owner


class Leveling(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data_manager = data_manager  # 전역 인스턴스 사용
        self.cooldowns = {}  # user_id: last_xp_time

    async def cog_load(self):
        """Cog 로드 시 실행"""
        if not self.reset_daily_gifts.is_running():
            self.reset_daily_gifts.start()

    async def add_xp(self, user_id: str, amount: int, guild: discord.Guild = None) -> bool:
        """XP 추가 및 레벨 업/다운 처리"""
        ensure_user(user_id, self.data_manager.data)
        user_data = self.data_manager.get_user_data(user_id)

        # XP 누적
        user_data["xp"] += amount

        # 주간 XP는 양수만 누적
        if amount > 0:
            user_data["weekly_xp"] = user_data.get("weekly_xp", 0) + amount

        # XP 히스토리 기록
        await self.data_manager.add_xp_history(user_id, amount)

        leveled_up = False
        leveled_down = False

        # ⚡ 레벨업 체크
        while user_data["xp"] >= Config.calculate_xp_for_level(user_data["level"]):
            needed_xp = Config.calculate_xp_for_level(user_data["level"])
            user_data["xp"] -= needed_xp
            user_data["level"] += 1
            leveled_up = True

        # ⚡ 레벨다운 체크 (XP가 음수일 때)
        while user_data["xp"] < 0 and user_data["level"] > 1:
            user_data["level"] -= 1
            user_data["xp"] += Config.calculate_xp_for_level(user_data["level"])
            leveled_down = True

        await self.data_manager.save_data()

        # 랭킹 역할 업데이트
        if guild and (leveled_up or leveled_down):
            ranking_cog = self.bot.get_cog('Ranking')
            if ranking_cog:
                self.bot.loop.create_task(ranking_cog.update_ranking_roles(guild))

        return leveled_up or leveled_down

    @commands.Cog.listener()
    async def on_message(self, message):
        """메시지 기반 XP 획득"""
        if message.author.bot or not message.guild:
            return

        uid = str(message.author.id)
        guild_id = str(message.guild.id)
        now = int(time.time())

        # 블랙리스트 채널/카테고리 확인
        guild_data = self.data_manager.get_guild_data(guild_id)
        for entry in guild_data.get("xp_blacklist", []):
            if entry["type"] == "channel" and entry["id"] == message.channel.id:
                return
            if entry["type"] == "category" and message.channel.category and entry["id"] == message.channel.category.id:
                return

        # 쿨다운 체크
        if uid in self.cooldowns and now - self.cooldowns[uid] < Config.XP_COOLDOWN:
            return

        # XP 계산 및 추가
        xp_gain = calculate_message_xp(message.content)
        leveled_up = await self.add_xp(uid, xp_gain, guild=message.guild)
        self.cooldowns[uid] = now

        # 레벨업 알림
        if leveled_up:
            await self.send_levelup_notification(message.author, uid, guild_id, message.guild)

    async def send_levelup_notification(self, member, user_id: str, guild_id: str, guild: discord.Guild):
        """레벨업 알림 전송"""
        user_level = self.data_manager.get_user_data(user_id)["level"]
        log_channel_id = self.data_manager.get_guild_data(guild_id).get("levelup_log_channel")
        channel_to_send = guild.get_channel(log_channel_id) if log_channel_id else None
        if not channel_to_send:
            return
        await channel_to_send.send(f"{member.mention} 님이 레벨업! 현재 레벨: {user_level}")

    # -------------------- 슬래시 명령어 --------------------

    @app_commands.command(name="레벨업로그채널설정")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(channel="레벨업 로그 채널")
    async def set_levelup_channel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        guild_id = str(interaction.guild.id)
        self.data_manager.ensure_guild(guild_id)
        self.data_manager.data["guilds"][guild_id]["levelup_log_channel"] = channel.id
        await self.data_manager.save_data()
        await interaction.response.send_message(f"✅ 레벨업 로그 채널이 {channel.mention} 으로 설정되었습니다.")

    @app_commands.command(name="레벨조회")
    @app_commands.describe(member="조회할 유저 (선택)")
    async def level_check(self, interaction, member: discord.Member = None):
        member = member or interaction.user
        uid = str(member.id)
        ensure_user(uid, self.data_manager.data)
        user_data = self.data_manager.get_user_data(uid)
        total_xp = sum(Config.calculate_xp_for_level(lvl) for lvl in range(1, user_data["level"])) + user_data["xp"]

        # 랭킹 계산
        all_users = self.data_manager.get_all_users_sorted_by_xp()
        # ✅ 수정된 부분 (ValueError 방지)
        rank_index = next((i for i, user in enumerate(all_users) if user[0] == uid), None)
        rank = rank_index + 1 if rank_index is not None else 0

        # XP 차이 계산 (다음 랭커와 비교)
        if rank_index and rank_index > 0:
            xp_gap = all_users[rank_index - 1][1] - total_xp
        else:
            xp_gap = 0

        embed = discord.Embed(
            title=f"{member.display_name} | 레벨 {user_data['level']}",
            description=f"다음 레벨까지: {Config.calculate_xp_for_level(user_data['level']) - user_data['xp']} XP",
            color=discord.Color.blue()
        )
        embed.add_field(
            name="현재 XP",
            value=f"{user_data['xp']} / {Config.calculate_xp_for_level(user_data['level'])}",
            inline=True
        )
        embed.add_field(name="총 XP", value=str(total_xp), inline=True)
        embed.add_field(name="랭킹", value=f"{rank}위", inline=False)
        embed.add_field(name="다음 랭커와 차이", value=f"{xp_gap} XP" if xp_gap else "현재 1위", inline=False)

        if member.avatar:
            embed.set_thumbnail(url=member.avatar.url)

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="레벨조정")
    @is_owner()
    @app_commands.describe(member="대상 유저", delta="레벨 변화량 (+/-)")
    async def level_adjust(self, interaction: discord.Interaction, member: discord.Member, delta: int):
        uid = str(member.id)
        ensure_user(uid, self.data_manager.data)
        user_data = self.data_manager.get_user_data(uid)
        user_data["level"] = max(1, user_data["level"] + delta)
        await self.data_manager.save_data()
        await interaction.response.send_message(f"✅ {member.mention}의 레벨을 {user_data['level']}로 조정했습니다")
        ranking_cog = self.bot.get_cog('Ranking')
        if ranking_cog:
            await ranking_cog.update_ranking_roles(interaction.guild)

    @app_commands.command(name="레벨설정")
    @is_owner()
    @app_commands.describe(member="대상 유저", level="설정할 레벨")
    async def level_set(self, interaction: discord.Interaction, member: discord.Member, level: int):
        uid = str(member.id)
        ensure_user(uid, self.data_manager.data)
        user_data = self.data_manager.get_user_data(uid)
        user_data["level"] = max(1, level)
        user_data["xp"] = 0
        await self.data_manager.save_data()
        await interaction.response.send_message(f"✅ {member.mention}의 레벨을 {level}로 설정했습니다")
        ranking_cog = self.bot.get_cog('Ranking')
        if ranking_cog:
            await ranking_cog.update_ranking_roles(interaction.guild)

    # -------------------- XP 블랙리스트 --------------------

    @app_commands.command(name="xp블랙리스트추가")
    @app_commands.describe(target="제외할 채널 또는 카테고리")
    @app_commands.checks.has_permissions(administrator=True)
    async def add_xp_blacklist(self, interaction: discord.Interaction, target: discord.abc.GuildChannel):
        guild_id = str(interaction.guild.id)
        self.data_manager.ensure_guild(guild_id)
        blacklist = self.data_manager.data["guilds"][guild_id].setdefault("xp_blacklist", [])
        if any(entry["id"] == target.id for entry in blacklist):
            await interaction.response.send_message("⚠️ 이미 블랙리스트에 등록되어 있습니다.", ephemeral=True)
            return
        entry_type = "category" if isinstance(target, discord.CategoryChannel) else "channel"
        blacklist.append({"id": target.id, "type": entry_type})
        await self.data_manager.save_data()
        await interaction.response.send_message(f"✅ {target.mention if hasattr(target, 'mention') else target.name} 이(가) XP 블랙리스트에 추가되었습니다.", ephemeral=True)

    @app_commands.command(name="xp블랙리스트제거")
    @app_commands.describe(target="제외 해제할 채널 또는 카테고리")
    @app_commands.checks.has_permissions(administrator=True)
    async def remove_xp_blacklist(self, interaction: discord.Interaction, target: discord.abc.GuildChannel):
        guild_id = str(interaction.guild.id)
        self.data_manager.ensure_guild(guild_id)
        blacklist = self.data_manager.data["guilds"][guild_id].get("xp_blacklist", [])
        before_count = len(blacklist)
        blacklist[:] = [e for e in blacklist if e["id"] != target.id]
        await self.data_manager.save_data()
        if before_count == len(blacklist):
            await interaction.response.send_message("⚠️ 해당 대상은 블랙리스트에 없습니다.", ephemeral=True)
            return
        await interaction.response.send_message(f"✅ {target.name} 이(가) 블랙리스트에서 제거되었습니다.", ephemeral=True)

    @app_commands.command(name="xp블랙리스트조회")
    @app_commands.checks.has_permissions(administrator=True)
    async def list_xp_blacklist(self, interaction: discord.Interaction):
        guild_id = str(interaction.guild.id)
        self.data_manager.ensure_guild(guild_id)
        blacklist = self.data_manager.data["guilds"][guild_id].get("xp_blacklist", [])
        if not blacklist:
            await interaction.response.send_message("✅ 현재 블랙리스트가 비어 있습니다.", ephemeral=True)
            return
        desc = ""
        for entry in blacklist:
            if entry["type"] == "channel":
                ch = interaction.guild.get_channel(entry["id"])
                desc += f"📘 채널: {ch.mention if ch else f'삭제된 채널({entry['id']})'}\n"
            else:
                cat = discord.utils.get(interaction.guild.categories, id=entry["id"])
                desc += f"📁 카테고리: {cat.name if cat else f'삭제된 카테고리({entry['id']})'}\n"
        embed = discord.Embed(title="📋 XP 블랙리스트 목록", description=desc, color=discord.Color.red())
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # -------------------- 일일 선물 초기화 --------------------

    @tasks.loop(minutes=60)
    async def reset_daily_gifts(self):
        """매일 자정 UTC 기준 일일 선물 초기화"""
        now = datetime.utcnow()
        if now.hour == 0:
            await self.data_manager.reset_daily_gifts()

    @reset_daily_gifts.before_loop
    async def before_reset(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Leveling(bot))