"""
랭킹 시스템 및 역할 자동화 Cog
- TOP 10 랭킹 조회
- 랭킹 기반 자동 역할 부여
- 랭킹 역할 설정 관리
"""

import discord
from discord.ext import commands
from discord import app_commands

from config import Config
from database.data_manager import DataManager
from utils.decorators import is_owner
from utils.helpers import ensure_user


class Ranking(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data_manager = DataManager()

    def total_xp_for_user(self, user_data: dict) -> int:
        """유저의 총 누적 XP 계산"""
        level = user_data.get("level", 1)
        current_xp = user_data.get("xp", 0)
        
        total = 0
        for l in range(1, level):
            if l <= 30:
                total += l**2 + l*100
            else:
                prev = 30**2 + 30*100
                for lvl in range(31, l+1):
                    prev += (lvl-30)**2 * 10
                total = prev
                break
        
        total += current_xp
        return total


    async def get_excluded_roles(self):
        """랭킹 제외 역할 목록 반환"""
        data = await self.data_manager.get_data()
        return data.get("excluded_ranking_roles", [])

    async def is_excluded_member(self, member: discord.Member) -> bool:
        """멤버가 제외 역할을 가졌는지 확인"""
        excluded_roles = await self.get_excluded_roles()
        return any(str(r.id) in excluded_roles for r in member.roles)

    async def update_ranking_roles(self, guild: discord.Guild):
        """랭킹 기반 자동 역할 업데이트 (제외 역할 반영)"""
        data = await self.data_manager.get_data()
        ranking_roles = data.get("ranking_roles", {})
        
        if not ranking_roles:
            return

        # 유저별 점수 계산 및 정렬
        users_scores = []
        for uid, udata in data.get("users", {}).items():
            users_scores.append((uid, self.total_xp_for_user(udata)))
        users_scores.sort(key=lambda x: x[1], reverse=True)

        role_limits = {"top10": 10, "top5": 5, "top3": 3, "top1": 1}
        assigned = {"top10": [], "top5": [], "top3": [], "top1": []}

        valid_members = []
        for uid, score in users_scores:
            member = guild.get_member(int(uid))
            if not member:
                continue
            # ✅ 제외 역할 가진 멤버는 건너뜀
            if await self.is_excluded_member(member):
                continue
            valid_members.append(member)

        # 제외 후 순위 재계산
        for idx, member in enumerate(valid_members):
            if idx < role_limits["top10"]:
                assigned["top10"].append(member)
            if idx < role_limits["top5"]:
                assigned["top5"].append(member)
            if idx < role_limits["top3"]:
                assigned["top3"].append(member)
            if idx < role_limits["top1"]:
                assigned["top1"].append(member)

        # 역할 업데이트
        for key, role_id in ranking_roles.items():
            if not role_id:
                continue
            role = guild.get_role(int(role_id))
            if not role:
                continue

            for member in assigned.get(key, []):
                if role not in member.roles:
                    try:
                        await member.add_roles(role, reason="랭킹 시스템 자동 역할 부여")
                    except Exception:
                        pass

            for member in list(role.members):
                if member not in assigned.get(key, []):
                    try:
                        await member.remove_roles(role, reason="랭킹 시스템 자동 역할 제거")
                    except Exception:
                        pass


    @app_commands.command(name="top10")
    @app_commands.checks.has_permissions(administrator=True)
    async def top10_ranking(self, interaction: discord.Interaction):
        """서버 TOP 10 랭킹 조회"""
        await interaction.response.defer(ephemeral=False)
        
        data = await self.data_manager.get_data()
        
        # 유저별 점수 계산
        users_scores = [
            (uid, self.total_xp_for_user(udata), udata.get("level", 1))
            for uid, udata in data.get("users", {}).items()
        ]
        users_scores.sort(key=lambda x: x[1], reverse=True)

        embed = discord.Embed(
            title="🏆 서버 TOP 10 랭킹",
            color=discord.Color.gold()
        )

        # TOP 10 출력
        for i, (uid, score, level) in enumerate(users_scores[:10], start=1):
            try:
                member = await self.bot.fetch_user(int(uid))
                rank_emoji = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, "🏅")
                embed.add_field(
                    name=f"{rank_emoji} {i}. {member.name}",
                    value=f"레벨: {level} | 총 XP: {score:,}",
                    inline=False
                )
            except Exception:
                continue

        # 내 순위 표시
        my_id = str(interaction.user.id)
        my_rank = None
        for idx, (uid, score, level) in enumerate(users_scores, start=1):
            if uid == my_id:
                my_rank = (idx, score, level)
                break

        if my_rank:
            embed.add_field(
                name="📌 내 순위",
                value=f"{my_rank[0]}등 | 레벨: {my_rank[2]} | 총 XP: {my_rank[1]:,}",
                inline=False
            )
        else:
            embed.add_field(
                name="📌 내 순위",
                value="기록이 없습니다.",
                inline=False
            )

        embed.set_footer(text=f"{interaction.guild.name} 서버")
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="랭킹역할설정")
    @app_commands.describe(순위="설정할 순위 (1, 3, 5, 10)", 역할="지정할 역할")
    @is_owner()
    async def set_ranking_role(self, interaction: discord.Interaction, 순위: int, 역할: discord.Role):
        """랭킹 역할 설정 (소유자 전용)"""
        if 순위 not in [1, 3, 5, 10]:
            await interaction.response.send_message(
                "❌ 순위는 1, 3, 5, 10 중 하나여야 합니다", 
                ephemeral=True
            )
            return

        data = await self.data_manager.get_data()
        
        if "ranking_roles" not in data:
            data["ranking_roles"] = {"top10": None, "top5": None, "top3": None, "top1": None}

        key = f"top{순위}"
        data["ranking_roles"][key] = 역할.id
        await self.data_manager.save_data()

        await interaction.response.send_message(
            f"✅ TOP {순위} 역할을 `{역할.name}` 으로 설정했습니다"
        )

        # 즉시 랭킹 역할 업데이트
        await self.update_ranking_roles(interaction.guild)

    @app_commands.command(name="랭킹역할제거")
    @app_commands.describe(순위="제거할 순위 (1, 3, 5, 10)")
    @is_owner()
    async def remove_ranking_role(self, interaction: discord.Interaction, 순위: int):
        """랭킹 역할 제거 (소유자 전용)"""
        if 순위 not in [1, 3, 5, 10]:
            await interaction.response.send_message(
                "❌ 순위는 1, 3, 5, 10 중 하나여야 합니다", 
                ephemeral=True
            )
            return

        data = await self.data_manager.get_data()
        key = f"top{순위}"
        
        if "ranking_roles" not in data or not data["ranking_roles"].get(key):
            await interaction.response.send_message(
                f"❌ TOP {순위} 역할이 설정되어 있지 않습니다", 
                ephemeral=True
            )
            return

        # 기존 역할 제거
        role_id = data["ranking_roles"][key]
        role = interaction.guild.get_role(int(role_id))
        if role:
            for member in role.members:
                try:
                    await member.remove_roles(role, reason="랭킹 역할 설정 제거")
                except Exception:
                    pass

        data["ranking_roles"][key] = None
        await self.data_manager.save_data()

        await interaction.response.send_message(
            f"✅ TOP {순위} 역할 설정을 제거했습니다"
        )

    @app_commands.command(name="랭킹역할조회")
    async def view_ranking_roles(self, interaction: discord.Interaction):
        """현재 설정된 랭킹 역할 조회"""
        data = await self.data_manager.get_data()
        ranking_roles = data.get("ranking_roles", {})

        embed = discord.Embed(
            title="🏆 랭킹 역할 설정",
            color=discord.Color.blue()
        )

        role_names = {
            "top1": "1위",
            "top3": "3위",
            "top5": "5위", 
            "top10": "10위"
        }

        for key, role_id in ranking_roles.items():
            rank_name = role_names.get(key, key)
            if role_id:
                role = interaction.guild.get_role(int(role_id))
                role_mention = role.mention if role else f"❌ 역할 없음 (ID: {role_id})"
            else:
                role_mention = "❌ 설정되지 않음"
            
            embed.add_field(
                name=f"TOP {rank_name}",
                value=role_mention,
                inline=True
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="랭킹업데이트")
    @app_commands.checks.has_permissions(administrator=True)
    async def manual_ranking_update(self, interaction: discord.Interaction):
        """수동으로 랭킹 역할 업데이트"""
        await interaction.response.defer(ephemeral=True)
        
        await self.update_ranking_roles(interaction.guild)
        
        await interaction.followup.send("✅ 랭킹 역할이 업데이트되었습니다")

  
    @app_commands.command(name="랭킹제외역할")
    @is_owner()
    @app_commands.describe(역할="랭킹에서 제외할 역할을 지정 또는 해제")
    async def manage_excluded_role(self, interaction: discord.Interaction, 역할: discord.Role):
        """랭킹에서 제외할 역할을 설정하거나 해제"""
        data = await self.data_manager.get_data()
        if "excluded_ranking_roles" not in data:
            data["excluded_ranking_roles"] = []

        role_id = str(역할.id)

        if role_id in data["excluded_ranking_roles"]:
            data["excluded_ranking_roles"].remove(role_id)
            msg = f"✅ `{역할.name}` 역할을 랭킹 제외 목록에서 제거했습니다."
        else:
            data["excluded_ranking_roles"].append(role_id)
            msg = f"✅ `{역할.name}` 역할을 랭킹 제외 목록에 추가했습니다."

        await self.data_manager.save_data()
        await interaction.response.send_message(msg, ephemeral=True)


    @app_commands.command(name="랭킹제외조회")
    async def view_excluded_roles(self, interaction: discord.Interaction):
        """현재 랭킹 제외 역할 조회"""
        data = await self.data_manager.get_data()
        excluded = data.get("excluded_ranking_roles", [])

        embed = discord.Embed(
            title="🚫 랭킹 제외 역할 목록",
            color=discord.Color.red()
        )

        if not excluded:
            embed.description = "❌ 제외된 역할이 없습니다."
        else:
            lines = []
            for rid in excluded:
                role = interaction.guild.get_role(int(rid))
                lines.append(role.mention if role else f"❌ (ID: {rid})")
            embed.description = "\n".join(lines)

        await interaction.response.send_message(embed=embed, ephemeral=True)



async def setup(bot):
    """Cog 설정 함수"""
    await bot.add_cog(Ranking(bot))