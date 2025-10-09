"""
선물 시스템 Cog
- 경험치 선물 기능
- 일일 선물 제한 관리
- 선물 기록 조회
"""

import discord
from discord.ext import commands
from discord import app_commands
import time
from datetime import datetime

from config import Config
from database.data_manager import DataManager
from utils.decorators import is_owner
from utils.helpers import ensure_user


class Gifts(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data_manager = DataManager()

    @app_commands.command(name="경험치선물")
    @app_commands.describe(member="선물 받을 유저", amount="선물할 XP 양")
    async def gift_xp(self, interaction: discord.Interaction, member: discord.Member, amount: int):
        """다른 유저에게 경험치 선물하기"""
        sender_id = str(interaction.user.id)
        receiver_id = str(member.id)
        
        # 자기 자신에게 선물 방지
        if sender_id == receiver_id:
            await interaction.response.send_message("❌ 자기 자신에게는 선물할 수 없습니다", ephemeral=True)
            return
        
        # 봇에게 선물 방지
        if member.bot:
            await interaction.response.send_message("❌ 봇에게는 선물할 수 없습니다", ephemeral=True)
            return
        
        data = await self.data_manager.get_data()
        ensure_user(sender_id)
        ensure_user(receiver_id)
        
        sender_data = data["users"][sender_id]
        
        # 선물 양 제한 검증
        if amount <= 0:
            await interaction.response.send_message("❌ 선물할 XP는 1 이상이어야 합니다", ephemeral=True)
            return
            
        if amount > Config.MAX_GIFT:
            await interaction.response.send_message(
                f"❌ 최대 {Config.MAX_GIFT} XP까지만 선물 가능합니다", 
                ephemeral=True
            )
            return
        
        # 일일 선물 횟수 제한 검증
        gifts_today = sender_data.get("gifts_today", 0)
        if gifts_today >= Config.MAX_GIFT_PER_DAY:
            await interaction.response.send_message(
                f"❌ 오늘 선물 횟수({Config.MAX_GIFT_PER_DAY})를 초과했습니다", 
                ephemeral=True
            )
            return
        
        # 보유 XP 검증
        if sender_data["xp"] < amount:
            await interaction.response.send_message("❌ 보유 XP가 부족합니다", ephemeral=True)
            return
        
        # 선물 처리
        sender_data["xp"] -= amount
        sender_data["gifts_today"] = gifts_today + 1
        
        # 받는 사람에게 XP 추가 (레벨링 Cog를 통해)
        leveling_cog = self.bot.get_cog('Leveling')
        if leveling_cog:
            await leveling_cog.add_xp(receiver_id, amount, guild=interaction.guild)
        else:
            # Leveling Cog가 없는 경우 직접 처리
            data["users"][receiver_id]["xp"] += amount
        
        # 선물 기록 저장
        if "gift_logs" not in data:
            data["gift_logs"] = []
        
        data["gift_logs"].append({
            "from": sender_id,
            "to": receiver_id,
            "amount": amount,
            "timestamp": int(time.time()),
            "guild_id": str(interaction.guild.id)
        })
        
        # 기록 제한 (최대 10000개)
        if len(data["gift_logs"]) > 10000:
            data["gift_logs"] = data["gift_logs"][-10000:]
        
        await self.data_manager.save_data()
        
        # 성공 메시지
        embed = discord.Embed(
            title="🎁 선물 완료!",
            description=f"{interaction.user.mention} → {member.mention}",
            color=discord.Color.green()
        )
        embed.add_field(name="선물 XP", value=f"{amount:,} XP", inline=True)
        embed.add_field(name="남은 일일 선물", value=f"{Config.MAX_GIFT_PER_DAY - sender_data['gifts_today']}/{Config.MAX_GIFT_PER_DAY}", inline=True)
        
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="선물기록")
    @app_commands.describe(member="조회할 유저 (선택)", 페이지="페이지 번호 (기본값: 1)")
    async def gift_logs(self, interaction: discord.Interaction, member: discord.Member = None, 페이지: int = 1):
        """선물 기록 조회"""
        # 관리자 또는 소유자만 전체 기록 조회 가능
        if not await self.bot.is_owner(interaction.user) and not interaction.user.guild_permissions.administrator:
            # 일반 유저는 자신의 기록만 조회 가능
            member = interaction.user
        
        data = await self.data_manager.get_data()
        logs = data.get("gift_logs", [])
        
        # 필터링 (특정 유저 또는 현재 서버)
        filtered_logs = []
        for log in logs:
            # 서버 필터링
            if log.get("guild_id") != str(interaction.guild.id):
                continue
            
            # 유저 필터링 (지정된 경우)
            if member and log["from"] != str(member.id) and log["to"] != str(member.id):
                continue
                
            filtered_logs.append(log)
        
        if not filtered_logs:
            target_name = f"{member.display_name}의 " if member else ""
            await interaction.response.send_message(f"❌ {target_name}선물 기록이 없습니다", ephemeral=True)
            return
        
        # 페이지네이션
        logs_per_page = 10
        max_page = (len(filtered_logs) + logs_per_page - 1) // logs_per_page
        페이지 = max(1, min(페이지, max_page))
        
        start_idx = (페이지 - 1) * logs_per_page
        end_idx = start_idx + logs_per_page
        page_logs = filtered_logs[start_idx:end_idx]
        
        embed = discord.Embed(
            title="🎁 선물 기록",
            color=discord.Color.blue()
        )
        
        if member:
            embed.description = f"{member.display_name}님의 선물 기록"
        
        for log in page_logs:
            try:
                sender = await self.bot.fetch_user(int(log["from"]))
                receiver = await self.bot.fetch_user(int(log["to"]))
                timestamp = datetime.fromtimestamp(log["timestamp"]).strftime("%Y-%m-%d %H:%M")
                
                embed.add_field(
                    name=f"{timestamp}",
                    value=f"{sender.name} → {receiver.name}\n`{log['amount']:,} XP`",
                    inline=True
                )
            except Exception:
                continue
        
        embed.set_footer(text=f"페이지 {페이지}/{max_page} | 총 {len(filtered_logs)}개 기록")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="일일선물초기화")
    @is_owner()
    @app_commands.describe(member="초기화할 유저 (선택, 없으면 전체)")
    async def reset_daily_gifts(self, interaction: discord.Interaction, member: discord.Member = None):
        """일일 선물 횟수 초기화 (소유자 전용)"""
        data = await self.data_manager.get_data()
        
        if member:
            # 특정 유저만 초기화
            uid = str(member.id)
            ensure_user(uid)
            data["users"][uid]["gifts_today"] = 0
            await self.data_manager.save_data()
            
            await interaction.response.send_message(
                f"✅ {member.mention}의 일일 선물 횟수를 초기화했습니다"
            )
        else:
            # 전체 유저 초기화
            count = 0
            for uid in data.get("users", {}):
                if data["users"][uid].get("gifts_today", 0) > 0:
                    data["users"][uid]["gifts_today"] = 0
                    count += 1
            
            await self.data_manager.save_data()
            
            await interaction.response.send_message(
                f"✅ 전체 유저({count}명)의 일일 선물 횟수를 초기화했습니다"
            )

    @app_commands.command(name="선물상태")
    async def gift_status(self, interaction: discord.Interaction):
        """내 선물 상태 조회"""
        uid = str(interaction.user.id)
        data = await self.data_manager.get_data()
        ensure_user(uid)
        
        user_data = data["users"][uid]
        gifts_used = user_data.get("gifts_today", 0)
        gifts_remaining = Config.MAX_GIFT_PER_DAY - gifts_used
        
        embed = discord.Embed(
            title="🎁 내 선물 상태",
            color=discord.Color.blue()
        )
        embed.add_field(name="보유 XP", value=f"{user_data['xp']:,} XP", inline=True)
        embed.add_field(name="오늘 선물한 횟수", value=f"{gifts_used}/{Config.MAX_GIFT_PER_DAY}", inline=True)
        embed.add_field(name="남은 선물 횟수", value=f"{gifts_remaining}회", inline=True)
        embed.add_field(name="선물 가능 최대 XP", value=f"{Config.MAX_GIFT:,} XP", inline=False)
        
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    """Cog 설정 함수"""
    await bot.add_cog(Gifts(bot))