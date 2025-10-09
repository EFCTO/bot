"""
이벤트 관리 Cog (eventbot.py 통합)
- 이벤트 생성 및 관리
- 당첨자 선정 및 리롤 기능
- 이벤트 참여 조건 설정
"""

import discord
from discord.ext import commands
from discord import app_commands
import random
import asyncio
from datetime import datetime, timedelta

from config import Config
from database.data_manager import DataManager
from utils.decorators import is_owner
from utils.helpers import ensure_user


class RerollModal(discord.ui.Modal, title="리롤 인원 설정"):
    """리롤 인원 설정 모달"""
    
    num = discord.ui.TextInput(
        label="리롤 인원 수",
        style=discord.TextStyle.short,
        placeholder="리롤할 당첨자 수를 입력하세요",
        required=True
    )

    def __init__(self, participants: list, prize_name: str, channel: discord.TextChannel, cog):
        super().__init__()
        self.participants = participants
        self.prize_name = prize_name
        self.channel = channel
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        try:
            reroll_count = int(self.num.value)
        except ValueError:
            await interaction.response.send_message("❌ 숫자를 입력하세요", ephemeral=True)
            return
        
        if reroll_count <= 0 or reroll_count > len(self.participants):
            await interaction.response.send_message(
                f"❌ 1 ~ {len(self.participants)} 사이의 수를 입력하세요",
                ephemeral=True
            )
            return

        # 새로운 당첨자 선정
        new_winners = random.sample(self.participants, reroll_count)
        winner_mentions = ", ".join([f"<@{uid}>" for uid in new_winners])

        embed = discord.Embed(
            title=f"🎲 {self.prize_name} 리롤 당첨자!",
            description=f"{winner_mentions}\n\n🎉 축하드립니다!",
            color=discord.Color.gold()
        )
        embed.set_footer(text=f"리롤 인원: {reroll_count}명 | 전체 참여자: {len(self.participants)}명")
        
        await self.channel.send(embed=embed)
        await interaction.response.send_message("✅ 리롤이 완료되었습니다", ephemeral=True)


class EventView(discord.ui.View):
    """이벤트 참여 UI 뷰"""
    
    def __init__(self, event_data: dict, cog):
        super().__init__(timeout=event_data["duration"])
        self.event_data = event_data
        self.cog = cog
        self.participants = []

    @discord.ui.button(label="🎉 이벤트 참여", style=discord.ButtonStyle.green)
    async def join_event(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        
        # 중복 참여 체크
        if uid in self.participants:
            await interaction.response.send_message(
                "❌ 이미 참여하셨습니다",
                ephemeral=True
            )
            return
        
        # 레벨 제한 체크
        min_level = self.event_data.get("min_level", 0)
        if min_level > 0:
            data = await self.cog.data_manager.get_data()
            ensure_user(uid)
            user_level = data["users"][uid]["level"]
            
            if user_level < min_level:
                await interaction.response.send_message(
                    f"❌ 최소 레벨 {min_level} 이상이어야 참여 가능합니다\n" +
                    f"현재 레벨: {user_level}",
                    ephemeral=True
                )
                return
        
        # 역할 제한 체크
        required_role_id = self.event_data.get("required_role_id")
        if required_role_id:
            if not any(role.id == required_role_id for role in interaction.user.roles):
                required_role = interaction.guild.get_role(required_role_id)
                role_name = required_role.name if required_role else "필수 역할"
                await interaction.response.send_message(
                    f"❌ {role_name} 역할이 있어야 참여 가능합니다",
                    ephemeral=True
                )
                return
        
        # 참여자 추가
        self.participants.append(uid)
        
        await interaction.response.send_message(
            f"✅ 이벤트 참여 완료! ({len(self.participants)}명 참여중)",
            ephemeral=True
        )

    async def on_timeout(self):
        """이벤트 시간 만료 시 당첨자 선정"""
        await self.select_winners()

    async def select_winners(self):
        """당첨자 선정 및 공지"""
        if not self.participants:
            embed = discord.Embed(
                title="❌ 이벤트 종료",
                description="참여자가 없어 이벤트가 종료되었습니다",
                color=discord.Color.grey()
            )
            channel = self.cog.bot.get_channel(self.event_data["channel_id"])
            if channel:
                await channel.send(embed=embed)
            return

        # 당첨자 선정
        winner_count = min(self.event_data["winner_count"], len(self.participants))
        winners = random.sample(self.participants, winner_count)
        winner_mentions = ", ".join([f"<@{uid}>" for uid in winners])

        # 당첨자 발표 임베드
        embed = discord.Embed(
            title=f"🎉 {self.event_data['prize_name']} 당첨자 발표!",
            description=f"{winner_mentions}\n\n축하드립니다! 🎊",
            color=discord.Color.gold()
        )
        embed.add_field(
            name="📊 이벤트 정보",
            value=f"당첨자: {winner_count}명\n총 참여자: {len(self.participants)}명\n개최자: <@{self.event_data['host_id']}>",
            inline=False
        )
        embed.set_footer(text="이벤트가 종료되었습니다")

        # 리롤 뷰 생성
        reroll_view = discord.ui.View(timeout=3600)  # 1시간 동안 리롤 가능

        async def reroll_callback(interaction: discord.Interaction):
            # 이벤트 관리자 권한 체크
            if not await self.cog.has_event_permission(interaction.user):
                await interaction.response.send_message(
                    "❌ 이벤트 관리 권한이 없습니다",
                    ephemeral=True
                )
                return
            
            await interaction.response.send_modal(
                RerollModal(self.participants, self.event_data['prize_name'], 
                           self.cog.bot.get_channel(self.event_data["channel_id"]), self.cog)
            )

        reroll_btn = discord.ui.Button(label="🎲 리롤", style=discord.ButtonStyle.secondary)
        reroll_btn.callback = reroll_callback
        reroll_view.add_item(reroll_btn)

        # 결과 전송
        channel = self.cog.bot.get_channel(self.event_data["channel_id"])
        if channel:
            await channel.send(embed=embed, view=reroll_view)


class Events(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data_manager = DataManager()
        self.active_events = {}  # event_id: EventView

    async def has_event_permission(self, user: discord.Member) -> bool:
        """이벤트 관리 권한 확인"""
        # 소유자는 항상 권한 있음
        if await self.bot.is_owner(user):
            return True
        
        # 관리자 권한 체크
        if user.guild_permissions.administrator:
            return True
        
        # 설정된 이벤트 관리자 역할 체크
        data = await self.data_manager.get_data()
        event_roles = data.get("event_roles", {})
        guild_event_role_id = event_roles.get(str(user.guild.id))
        
        if guild_event_role_id:
            return any(role.id == guild_event_role_id for role in user.roles)
        
        return False

    @app_commands.command(name="이벤트")
    @app_commands.describe(
        상품명="이벤트 상품명",
        당첨자수="당첨자 수",
        기간="이벤트 기간 (분 단위)",
        개최자="이벤트 개최자",
        채널="이벤트 진행 채널",
        렙제="최소 참여 레벨 (선택)",
        역할제한="필수 역할 (선택)"
    )
    async def create_event(
        self,
        interaction: discord.Interaction,
        상품명: str,
        당첨자수: int,
        기간: int,
        개최자: discord.Member,
        채널: discord.TextChannel,
        렙제: int = 0,
        역할제한: discord.Role = None
    ):
        """이벤트 생성"""
        # 권한 체크
        if not await self.has_event_permission(interaction.user):
            await interaction.response.send_message(
                "❌ 이벤트 생성 권한이 없습니다",
                ephemeral=True
            )
            return
        
        # 입력값 검증
        if 당첨자수 <= 0:
            await interaction.response.send_message(
                "❌ 당첨자 수는 1명 이상이어야 합니다",
                ephemeral=True
            )
            return
        
        if 기간 <= 0 or 기간 > 10080:  # 최대 1주일
            await interaction.response.send_message(
                "❌ 이벤트 기간은 1분 ~ 7일(10080분) 사이여야 합니다",
                ephemeral=True
            )
            return
        
        # 이벤트 데이터 생성
        event_data = {
            "prize_name": 상품명,
            "winner_count": 당첨자수,
            "duration": 기간 * 60,  # 초 단위로 변환
            "host_id": 개최자.id,
            "channel_id": 채널.id,
            "min_level": 렙제,
            "required_role_id": 역할제한.id if 역할제한 else None,
            "created_by": interaction.user.id,
            "created_at": datetime.utcnow().isoformat()
        }
        
        # 이벤트 임베드 생성
        embed = discord.Embed(
            title=f"🎁 {상품명}",
            description="🎉 버튼을 눌러 이벤트에 참여하세요!",
            color=discord.Color.green()
        )
        
        embed.add_field(name="🏆 당첨자 수", value=f"{당첨자수}명", inline=True)
        embed.add_field(name="👤 개최자", value=개최자.mention, inline=True)
        
        end_time = datetime.utcnow() + timedelta(minutes=기간)
        embed.add_field(name="⏰ 종료 시간", value=f"<t:{int(end_time.timestamp())}:F>", inline=False)
        
        if 렙제 > 0:
            embed.add_field(name="📊 레벨 제한", value=f"레벨 {렙제} 이상", inline=True)
        
        if 역할제한:
            embed.add_field(name="🎭 역할 제한", value=역할제한.mention, inline=True)
        
        embed.add_field(name="👥 참여 현황", value="0명 참여", inline=True)
        embed.set_footer(text=f"이벤트 ID: {id(event_data)} | 생성자: {interaction.user.display_name}")
        
        # 이벤트 뷰 생성 및 전송
        event_view = EventView(event_data, self)
        self.active_events[id(event_data)] = event_view
        
        await 채널.send(embed=embed, view=event_view)
        await interaction.response.send_message("✅ 이벤트가 생성되었습니다!", ephemeral=True)
        
        # 이벤트 로깅
        await self.log_event_creation(event_data)

    async def log_event_creation(self, event_data: dict):
        """이벤트 생성 로깅"""
        data = await self.data_manager.get_data()
        
        if "event_logs" not in data:
            data["event_logs"] = []
        
        log_entry = {
            "type": "create",
            "event_data": event_data,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        data["event_logs"].append(log_entry)
        
        # 로그 제한 (최대 1000개)
        if len(data["event_logs"]) > 1000:
            data["event_logs"] = data["event_logs"][-1000:]
        
        await self.data_manager.save_data()

    @app_commands.command(name="이벤트관리자")
    @is_owner()
    @app_commands.describe(역할="이벤트 관리자 역할")
    async def set_event_admin_role(self, interaction: discord.Interaction, 역할: discord.Role):
        """이벤트 관리자 역할 설정 (소유자 전용)"""
        data = await self.data_manager.get_data()
        
        if "event_roles" not in data:
            data["event_roles"] = {}
        
        data["event_roles"][str(interaction.guild.id)] = 역할.id
        await self.data_manager.save_data()
        
        await interaction.response.send_message(
            f"✅ 이벤트 관리자 역할을 {역할.mention}으로 설정했습니다",
            ephemeral=True
        )

    @app_commands.command(name="이벤트목록")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def list_active_events(self, interaction: discord.Interaction):
        """활성 이벤트 목록 조회"""
        if not self.active_events:
            await interaction.response.send_message(
                "❌ 현재 진행 중인 이벤트가 없습니다",
                ephemeral=True
            )
            return
        
        embed = discord.Embed(
            title="🎉 활성 이벤트 목록",
            color=discord.Color.blue()
        )
        
        for event_id, event_view in self.active_events.items():
            event_data = event_view.event_data
            channel = self.bot.get_channel(event_data["channel_id"])
            host = self.bot.get_user(event_data["host_id"])
            
            field_value = f"채널: {channel.mention if channel else '알 수 없음'}\n"
            field_value += f"개최자: {host.mention if host else '알 수 없음'}\n"
            field_value += f"당첨자 수: {event_data['winner_count']}명\n"
            field_value += f"참여자: {len(event_view.participants)}명"
            
            embed.add_field(
                name=f"🎁 {event_data['prize_name']}",
                value=field_value,
                inline=False
            )
        
        embed.set_footer(text=f"총 {len(self.active_events)}개의 활성 이벤트")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="이벤트강제종료")
    @app_commands.describe(이벤트아이디="종료할 이벤트 ID")
    @app_commands.checks.has_permissions(administrator=True)
    async def force_end_event(self, interaction: discord.Interaction, 이벤트아이디: str):
        """이벤트 강제 종료 (관리자 전용)"""
        try:
            event_id = int(이벤트아이디)
        except ValueError:
            await interaction.response.send_message(
                "❌ 올바른 이벤트 ID를 입력하세요",
                ephemeral=True
            )
            return
        
        if event_id not in self.active_events:
            await interaction.response.send_message(
                "❌ 해당 이벤트를 찾을 수 없습니다",
                ephemeral=True
            )
            return
        
        event_view = self.active_events[event_id]
        event_data = event_view.event_data
        
        # 이벤트 강제 종료
        event_view.stop()
        await event_view.select_winners()
        del self.active_events[event_id]
        
        await interaction.response.send_message(
            f"✅ 이벤트 '{event_data['prize_name']}'이(가) 강제 종료되었습니다"
        )

    @app_commands.command(name="이벤트통계")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def event_statistics(self, interaction: discord.Interaction):
        """이벤트 통계 조회"""
        data = await self.data_manager.get_data()
        event_logs = data.get("event_logs", [])
        
        if not event_logs:
            await interaction.response.send_message(
                "❌ 이벤트 기록이 없습니다",
                ephemeral=True
            )
            return
        
        total_events = len(event_logs)
        active_events = len(self.active_events)
        
        # 최근 7일간 이벤트 수
        week_ago = datetime.utcnow() - timedelta(days=7)
        recent_events = 0
        
        for log in event_logs:
            log_time = datetime.fromisoformat(log["timestamp"])
            if log_time > week_ago:
                recent_events += 1
        
        embed = discord.Embed(
            title="📊 이벤트 통계",
            color=discord.Color.blue()
        )
        
        embed.add_field(name="전체 이벤트", value=f"{total_events}개", inline=True)
        embed.add_field(name="활성 이벤트", value=f"{active_events}개", inline=True)
        embed.add_field(name="최근 7일", value=f"{recent_events}개", inline=True)
        
        # 이벤트 관리자 역할 정보
        event_roles = data.get("event_roles", {})
        admin_role_id = event_roles.get(str(interaction.guild.id))
        
        if admin_role_id:
            admin_role = interaction.guild.get_role(int(admin_role_id))
            role_name = admin_role.mention if admin_role else "❌ 역할 없음"
        else:
            role_name = "❌ 설정되지 않음"
        
        embed.add_field(name="관리자 역할", value=role_name, inline=False)
        
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    """Cog 설정 함수"""
    await bot.add_cog(Events(bot))