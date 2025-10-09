"""
보물상자 이벤트 시스템 Cog
- 다양한 등급의 보물상자 생성
- 선착순 참여 시스템
- 보물상자 생성 권한 관리
"""

import discord
from discord.ext import commands
from discord import app_commands
import random

from config import Config
from database.data_manager import DataManager
from utils.decorators import is_owner
from utils.helpers import ensure_user


class TreasureView(discord.ui.View):
    """보물상자 UI 뷰"""
    
    def __init__(self, grade: str, max_participants: int, cog):
        super().__init__(timeout=3600)  # 1시간 타임아웃
        self.grade = grade
        self.max_participants = max_participants
        self.claimed = set()
        self.cog = cog

    @discord.ui.button(label="🎁 보물상자 열기", style=discord.ButtonStyle.green)
    async def open_treasure(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        
        # 이미 참여 체크
        if uid in self.claimed:
            await interaction.response.send_message(
                "❌ 이미 이 보물상자에서 보상을 받았습니다", 
                ephemeral=True
            )
            return
        
        # 선착순 마감 체크
        if len(self.claimed) >= self.max_participants:
            await interaction.response.send_message(
                "❌ 이미 선착순이 마감되었습니다", 
                ephemeral=True
            )
            return
        
        # 유저 데이터 확인
        data = await self.cog.data_manager.get_data()
        ensure_user(uid)
        
        user_level = data["users"][uid]["level"]
        
        # 등급별 보상 계산
        xp_reward = self.calculate_reward(user_level)
        
        # 참여자 목록에 추가
        self.claimed.add(uid)
        
        # XP 추가 (Leveling Cog를 통해)
        leveling_cog = self.cog.bot.get_cog('Leveling')
        if leveling_cog:
            await leveling_cog.add_xp(uid, xp_reward, guild=interaction.guild)
        
        await interaction.response.send_message(
            f"✅ 보물상자를 열었습니다! 🎁", 
            ephemeral=True
        )
        
        # 결과 공지
        if xp_reward >= 0:
            await interaction.channel.send(
                f"🎉 {interaction.user.mention} 님이 **{self.grade}** 보물상자를 열어 "
                f"**{xp_reward:,} XP**를 획득했습니다! ({len(self.claimed)}/{self.max_participants})"
            )
        else:
            await interaction.channel.send(
                f"💥 {interaction.user.mention} 님이 **{self.grade}** 보물상자를 열어 "
                f"**{abs(xp_reward):,} XP**를 잃었습니다... ({len(self.claimed)}/{self.max_participants})"
            )
        
        # 모든 인원이 참여했으면 버튼 비활성화
        if len(self.claimed) >= self.max_participants:
            button.disabled = True
            button.label = "🔒 마감됨"
            await interaction.edit_original_response(view=self)

    def calculate_reward(self, user_level: int) -> int:
        """등급별 보상 계산"""
        if self.grade == "일반":
            return random.randint(100, 300)
        elif self.grade == "레어":
            return random.randint(200, 500)
        elif self.grade == "에픽":
            return user_level * random.randint(150, 250)
        elif self.grade == "레전더리":
            return user_level * random.randint(400, 600)
        elif self.grade == "꽝":
            return -random.randint(100, 400)
        else:
            return 0


class Treasure(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data_manager = DataManager()

    async def has_treasure_permission(self, user: discord.Member) -> bool:
        """보물상자 생성 권한 확인"""
        # 소유자는 항상 권한 있음
        if await self.bot.is_owner(user):
            return True
        
        # 데이터에서 권한 확인
        data = await self.data_manager.get_data()
        allowed_users = data.get("treasure_allowed_users", [])
        return str(user.id) in allowed_users

    @app_commands.command(name="보물상자생성")
    @app_commands.describe(등급="보물상자 등급", 선착인원="선착순 참여 인원")
    @app_commands.choices(등급=[
        app_commands.Choice(name="일반 (100~300 XP)", value="일반"),
        app_commands.Choice(name="레어 (200~500 XP)", value="레어"), 
        app_commands.Choice(name="에픽 (레벨 × 150~250 XP)", value="에픽"),
        app_commands.Choice(name="레전더리 (레벨 × 400~600 XP)", value="레전더리"),
        app_commands.Choice(name="꽝 (-100~-400 XP)", value="꽝")
    ])
    async def create_treasure(self, interaction: discord.Interaction, 등급: str, 선착인원: int):
        """보물상자 생성"""
        # 권한 체크
        if not await self.has_treasure_permission(interaction.user):
            await interaction.response.send_message(
                "❌ 보물상자 생성 권한이 없습니다", 
                ephemeral=True
            )
            return
        
        # 입력값 검증
        valid_grades = ["일반", "레어", "에픽", "레전더리", "꽝"]
        if 등급 not in valid_grades:
            await interaction.response.send_message(
                f"❌ 등급은 {', '.join(valid_grades)} 중 하나여야 합니다", 
                ephemeral=True
            )
            return
        
        if 선착인원 <= 0 or 선착인원 > 100:
            await interaction.response.send_message(
                "❌ 선착인원은 1~100명 사이여야 합니다", 
                ephemeral=True
            )
            return
        
        # 보물상자 임베드 생성
        grade_colors = {
            "일반": discord.Color.light_grey(),
            "레어": discord.Color.blue(),
            "에픽": discord.Color.purple(),
            "레전더리": discord.Color.gold(),
            "꽝": discord.Color.red()
        }
        
        grade_emojis = {
            "일반": "📦",
            "레어": "💎",
            "에픽": "🔮",
            "레전더리": "👑",
            "꽝": "💣"
        }
        
        embed = discord.Embed(
            title=f"{grade_emojis.get(등급, '🎁')} {등급} 보물상자!",
            description=f"빠르게 클릭하세요! 선착순 **{선착인원}명**\n\n" +
                       f"💰 **보상 범위:**\n{self.get_reward_description(등급)}",
            color=grade_colors.get(등급, discord.Color.green())
        )
        embed.add_field(name="개최자", value=interaction.user.mention, inline=True)
        embed.add_field(name="참여 현황", value="0명 참여", inline=True)
        embed.set_footer(text="보물상자는 1시간 후 자동으로 만료됩니다")
        
        # 뷰 생성 및 메시지 전송
        view = TreasureView(등급, 선착인원, self)
        
        await interaction.response.send_message(embed=embed, view=view)
        await interaction.followup.send(
            "✅ 보물상자가 생성되었습니다!", 
            ephemeral=True
        )

    def get_reward_description(self, grade: str) -> str:
        """등급별 보상 설명"""
        descriptions = {
            "일반": "100 ~ 300 XP",
            "레어": "200 ~ 500 XP",
            "에픽": "레벨 × 150 ~ 250 XP",
            "레전더리": "레벨 × 400 ~ 600 XP",
            "꽝": "-100 ~ -400 XP (감소!)"
        }
        return descriptions.get(grade, "알 수 없음")

    @app_commands.command(name="보물상자권한추가")
    @is_owner()
    @app_commands.describe(member="권한을 부여할 유저")
    async def add_treasure_permission(self, interaction: discord.Interaction, member: discord.Member):
        """보물상자 생성 권한 추가 (소유자 전용)"""
        uid = str(member.id)
        data = await self.data_manager.get_data()
        
        if "treasure_allowed_users" not in data:
            data["treasure_allowed_users"] = []
        
        if uid in data["treasure_allowed_users"]:
            await interaction.response.send_message(
                f"❌ {member.mention}님은 이미 보물상자 생성 권한을 가지고 있습니다",
                ephemeral=True
            )
            return
        
        data["treasure_allowed_users"].append(uid)
        await self.data_manager.save_data()
        
        await interaction.response.send_message(
            f"✅ {member.mention}님에게 보물상자 생성 권한을 부여했습니다"
        )

    @app_commands.command(name="보물상자권한삭제")
    @is_owner()
    @app_commands.describe(member="권한을 제거할 유저")
    async def remove_treasure_permission(self, interaction: discord.Interaction, member: discord.Member):
        """보물상자 생성 권한 제거 (소유자 전용)"""
        uid = str(member.id)
        data = await self.data_manager.get_data()
        
        allowed_users = data.get("treasure_allowed_users", [])
        
        if uid not in allowed_users:
            await interaction.response.send_message(
                f"❌ {member.mention}님은 보물상자 생성 권한이 없습니다",
                ephemeral=True
            )
            return
        
        data["treasure_allowed_users"].remove(uid)
        await self.data_manager.save_data()
        
        await interaction.response.send_message(
            f"✅ {member.mention}님의 보물상자 생성 권한을 제거했습니다"
        )

    @app_commands.command(name="보물상자권한목록")
    @app_commands.checks.has_permissions(administrator=True)
    async def list_treasure_permissions(self, interaction: discord.Interaction):
        """보물상자 생성 권한 목록 조회"""
        data = await self.data_manager.get_data()
        allowed_users = data.get("treasure_allowed_users", [])
        
        if not allowed_users:
            await interaction.response.send_message(
                "❌ 보물상자 생성 권한을 가진 유저가 없습니다",
                ephemeral=True
            )
            return
        
        embed = discord.Embed(
            title="🎁 보물상자 생성 권한 목록",
            color=discord.Color.blue()
        )
        
        user_mentions = []
        for uid in allowed_users:
            try:
                user = await self.bot.fetch_user(int(uid))
                user_mentions.append(f"• {user.name} (`{uid}`)")
            except Exception:
                user_mentions.append(f"• 알 수 없는 유저 (`{uid}`)")
        
        embed.description = "\n".join(user_mentions)
        embed.set_footer(text=f"총 {len(allowed_users)}명")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    """Cog 설정 함수"""
    await bot.add_cog(Treasure(bot))