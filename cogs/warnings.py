"""
경고 시스템 Cog (ticket.py 통합)
- 경고 발급 및 관리
- 처벌 수위별 역할 부여
- 자동 밴 기능
"""

import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime
import uuid

from config import Config
from database.data_manager import DataManager
from utils.decorators import is_owner


class WarningModal(discord.ui.Modal, title="경고 발급"):
    """경고 발급 모달"""
    
    user_id = discord.ui.TextInput(
        label="유저 ID (숫자)",
        style=discord.TextStyle.short,
        placeholder="123456789012345678",
        required=True
    )
    reason = discord.ui.TextInput(
        label="사유",
        style=discord.TextStyle.paragraph,
        placeholder="경고 사유를 입력하세요",
        required=True
    )
    level = discord.ui.TextInput(
        label="처벌 수위",
        style=discord.TextStyle.short,
        placeholder="예: 주의, 경고1, 경고2, 경고3, 밴",
        required=True
    )
    role_choice = discord.ui.TextInput(
        label="경고 역할 지급 (선택)",
        style=discord.TextStyle.short,
        placeholder="주의, 경고1, 경고2, 경고3 중 입력",
        required=False
    )

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        
        try:
            user = guild.get_member(int(self.user_id.value))
        except ValueError:
            await interaction.response.send_message(
                "❌ 올바른 유저 ID를 입력하세요",
                ephemeral=True
            )
            return
        
        if not user:
            await interaction.response.send_message(
                "❌ 해당 ID의 유저를 찾을 수 없습니다",
                ephemeral=True
            )
            return

        # 경고 데이터 생성
        warning_data = {
            "id": str(uuid.uuid4()),
            "user_id": self.user_id.value,
            "reason": self.reason.value,
            "level": self.level.value,
            "role_given": None,
            "banned": False,
            "moderator_id": str(interaction.user.id),
            "timestamp": datetime.utcnow().isoformat(),
            "deleted": False
        }

        # 경고 역할 처리
        role_given = None
        if self.role_choice.value:
            data = await self.cog.data_manager.get_data()
            role_map = data.get("warning_roles", {})
            
            if self.role_choice.value in role_map:
                role_id = role_map[self.role_choice.value]
                role = guild.get_role(int(role_id))
                if role:
                    try:
                        await user.add_roles(role, reason=f"경고 발급: {self.reason.value}")
                        role_given = role.name
                        warning_data["role_given"] = role.name
                    except Exception as e:
                        await interaction.response.send_message(
                            f"❌ 역할 부여 실패: {e}",
                            ephemeral=True
                        )
                        return

        # 밴 처리
        banned = False
        if self.level.value.strip().lower() == "밴":
            try:
                await user.ban(reason=self.reason.value)
                banned = True
                warning_data["banned"] = True
            except Exception as e:
                await interaction.response.send_message(
                    f"❌ 밴 실패: {e}",
                    ephemeral=True
                )
                return

        # 경고 데이터 저장
        await self.cog.save_warning(warning_data)

        # 결과 임베드 생성
        embed = discord.Embed(
            title="⚠️ 경고 발급",
            color=discord.Color.red()
        )
        embed.add_field(name="대상 유저", value=user.mention, inline=False)
        embed.add_field(name="사유", value=self.reason.value, inline=False)
        embed.add_field(name="처벌 수위", value=self.level.value, inline=True)
        embed.add_field(name="경고 담당자", value=interaction.user.mention, inline=True)
        
        if role_given:
            embed.add_field(name="역할 지급", value=role_given, inline=True)
        
        if banned:
            embed.add_field(
                name="처벌 결과",
                value="🚫 유저가 서버에서 밴되었습니다",
                inline=False
            )
        
        embed.set_footer(text=f"경고 ID: {warning_data['id']}")
        embed.timestamp = datetime.utcnow()

        await interaction.response.send_message(embed=embed)


class Warnings(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data_manager = DataManager()

    async def save_warning(self, warning_data: dict):
        """경고 데이터 저장"""
        data = await self.data_manager.get_data()
        
        if "warnings" not in data:
            data["warnings"] = {}
        
        user_id = warning_data["user_id"]
        if user_id not in data["warnings"]:
            data["warnings"][user_id] = []
        
        data["warnings"][user_id].append(warning_data)
        await self.data_manager.save_data()

    @app_commands.command(name="경고")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warn_user(self, interaction: discord.Interaction):
        """유저에게 경고 발급"""
        await interaction.response.send_modal(WarningModal(self))

    @app_commands.command(name="경고목록")
    @app_commands.describe(member="조회할 유저", 페이지="페이지 번호")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warning_list(self, interaction: discord.Interaction, member: discord.Member, 페이지: int = 1):
        """유저의 경고 목록 조회"""
        data = await self.data_manager.get_data()
        user_warnings = data.get("warnings", {}).get(str(member.id), [])
        
        # 삭제되지 않은 경고만 필터링
        active_warnings = [w for w in user_warnings if not w.get("deleted", False)]
        
        if not active_warnings:
            await interaction.response.send_message(
                f"❌ {member.mention}님의 경고 기록이 없습니다",
                ephemeral=True
            )
            return
        
        # 페이지네이션
        warnings_per_page = 5
        max_page = (len(active_warnings) + warnings_per_page - 1) // warnings_per_page
        페이지 = max(1, min(페이지, max_page))
        
        start_idx = (페이지 - 1) * warnings_per_page
        end_idx = start_idx + warnings_per_page
        page_warnings = active_warnings[start_idx:end_idx]
        
        embed = discord.Embed(
            title=f"⚠️ {member.display_name}님의 경고 목록",
            color=discord.Color.orange()
        )
        
        for i, warning in enumerate(page_warnings, start=start_idx + 1):
            try:
                moderator = await self.bot.fetch_user(int(warning["moderator_id"]))
                moderator_name = moderator.name
            except Exception:
                moderator_name = "알 수 없는 관리자"
            
            timestamp = datetime.fromisoformat(warning["timestamp"]).strftime("%Y-%m-%d %H:%M")
            
            field_value = f"**사유:** {warning['reason']}\n"
            field_value += f"**처벌 수위:** {warning['level']}\n"
            field_value += f"**담당자:** {moderator_name}\n"
            field_value += f"**일시:** {timestamp}"
            
            if warning.get("role_given"):
                field_value += f"\n**역할 지급:** {warning['role_given']}"
            
            if warning.get("banned"):
                field_value += f"\n**결과:** 밴 처리됨"
            
            embed.add_field(
                name=f"#{i} 경고 (ID: {warning['id'][:8]}...)",
                value=field_value,
                inline=False
            )
        
        embed.set_footer(text=f"페이지 {페이지}/{max_page} | 총 {len(active_warnings)}개 경고")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="경고삭제")
    @app_commands.describe(경고아이디="삭제할 경고의 ID (앞 8자리)")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def delete_warning(self, interaction: discord.Interaction, 경고아이디: str):
        """경고 삭제"""
        data = await self.data_manager.get_data()
        
        # 경고 찾기
        found_warning = None
        found_user_id = None
        
        for user_id, warnings in data.get("warnings", {}).items():
            for warning in warnings:
                if warning["id"].startswith(경고아이디) and not warning.get("deleted", False):
                    found_warning = warning
                    found_user_id = user_id
                    break
            if found_warning:
                break
        
        if not found_warning:
            await interaction.response.send_message(
                f"❌ 경고 ID `{경고아이디}`를 찾을 수 없습니다",
                ephemeral=True
            )
            return
        
        # 경고 삭제 (소프트 삭제)
        found_warning["deleted"] = True
        found_warning["deleted_by"] = str(interaction.user.id)
        found_warning["deleted_at"] = datetime.utcnow().isoformat()
        
        await self.data_manager.save_data()
        
        # 대상 유저 정보
        try:
            target_user = await self.bot.fetch_user(int(found_user_id))
            user_mention = target_user.mention
        except Exception:
            user_mention = f"<@{found_user_id}>"
        
        await interaction.response.send_message(
            f"✅ {user_mention}님의 경고가 삭제되었습니다\n" +
            f"**경고 ID:** `{found_warning['id'][:8]}...`\n" +
            f"**사유:** {found_warning['reason']}"
        )

    @app_commands.command(name="경고역할설정")
    @app_commands.describe(경고등급="경고 등급 (주의, 경고1, 경고2, 경고3)", 역할="지정할 역할")
    @is_owner()
    async def set_warning_role(self, interaction: discord.Interaction, 경고등급: str, 역할: discord.Role):
        """경고 등급별 역할 설정"""
        valid_levels = ["주의", "경고1", "경고2", "경고3"]
        if 경고등급 not in valid_levels:
            await interaction.response.send_message(
                f"❌ 경고등급은 {', '.join(valid_levels)} 중 하나여야 합니다",
                ephemeral=True
            )
            return
        
        data = await self.data_manager.get_data()
        
        if "warning_roles" not in data:
            data["warning_roles"] = {}
        
        data["warning_roles"][경고등급] = 역할.id
        await self.data_manager.save_data()
        
        await interaction.response.send_message(
            f"✅ `{경고등급}` 등급의 경고 역할을 `{역할.name}`으로 설정했습니다"
        )

    @app_commands.command(name="경고역할목록")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warning_roles_list(self, interaction: discord.Interaction):
        """설정된 경고 역할 목록 조회"""
        data = await self.data_manager.get_data()
        warning_roles = data.get("warning_roles", {})
        
        if not warning_roles:
            await interaction.response.send_message(
                "❌ 설정된 경고 역할이 없습니다",
                ephemeral=True
            )
            return
        
        embed = discord.Embed(
            title="⚠️ 경고 역할 설정",
            color=discord.Color.orange()
        )
        
        for level, role_id in warning_roles.items():
            role = interaction.guild.get_role(int(role_id))
            if role:
                embed.add_field(
                    name=level,
                    value=role.mention,
                    inline=True
                )
            else:
                embed.add_field(
                    name=level,
                    value=f"❌ 역할 없음 (ID: {role_id})",
                    inline=True
                )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="경고통계")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warning_stats(self, interaction: discord.Interaction):
        """서버 경고 통계"""
        data = await self.data_manager.get_data()
        all_warnings = data.get("warnings", {})
        
        total_warnings = 0
        active_warnings = 0
        banned_count = 0
        level_counts = {}
        
        for user_id, warnings in all_warnings.items():
            for warning in warnings:
                total_warnings += 1
                
                if not warning.get("deleted", False):
                    active_warnings += 1
                    
                if warning.get("banned", False):
                    banned_count += 1
                
                level = warning.get("level", "알 수 없음")
                level_counts[level] = level_counts.get(level, 0) + 1
        
        embed = discord.Embed(
            title="📊 경고 통계",
            color=discord.Color.blue()
        )
        
        embed.add_field(name="전체 경고", value=f"{total_warnings}개", inline=True)
        embed.add_field(name="활성 경고", value=f"{active_warnings}개", inline=True)
        embed.add_field(name="밴 처리", value=f"{banned_count}명", inline=True)
        
        if level_counts:
            level_text = "\n".join([f"{level}: {count}개" for level, count in sorted(level_counts.items())])
            embed.add_field(name="처벌 수위별", value=level_text, inline=False)
        
        embed.set_footer(text=f"대상 유저: {len(all_warnings)}명")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    """Cog 설정 함수"""
    await bot.add_cog(Warnings(bot))