"""
배틀 시스템 Cog
- 전투형 배틀 (다중 참여자)
- XP 배팅 시스템
- 승자 독식 방식
"""

import discord
from discord.ext import commands
from discord import app_commands
import random
import asyncio

from config import Config
from database.data_manager import DataManager
from utils.helpers import ensure_user


class BattleView(discord.ui.View):
    """배틀 참가 UI 뷰"""
    
    def __init__(self, bet_amount: int, cog, initiator_id: str):
        super().__init__(timeout=Config.BATTLE_JOIN_TIME)
        self.bet_amount = bet_amount
        self.cog = cog
        self.initiator_id = initiator_id
        self.participants = set()
        self.battle_started = False

    @discord.ui.button(label="⚔️ 배틀 참가", style=discord.ButtonStyle.red)
    async def join_battle(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        
        # 이미 참가 체크
        if uid in self.participants:
            await interaction.response.send_message(
                "❌ 이미 참가하셨습니다",
                ephemeral=True
            )
            return
        
        # 유저 데이터 확인
        data = await self.cog.data_manager.get_data()
        ensure_user(uid)
        
        # 보유 XP 확인
        if data["users"][uid]["xp"] < self.bet_amount:
            await interaction.response.send_message(
                f"❌ 배팅에 필요한 {self.bet_amount:,} XP가 부족합니다\n" +
                f"현재 보유: {data['users'][uid]['xp']:,} XP",
                ephemeral=True
            )
            return
        
        # 참가자 추가
        self.participants.add(uid)
        
        await interaction.response.send_message(
            f"✅ 배틀 참가 완료! ({len(self.participants)}명 참여중)",
            ephemeral=True
        )
        
        # 임베드 업데이트
        embed = discord.Embed(
            title="⚔️ 전투형 배틀",
            description=f"**배팅 XP:** {self.bet_amount:,} XP\n" +
                       f"**참여자:** {len(self.participants)}명\n" +
                       f"**남은 시간:** {Config.BATTLE_JOIN_TIME}초",
            color=discord.Color.red()
        )
        embed.add_field(
            name="💰 상금",
            value=f"승자가 {self.bet_amount * len(self.participants):,} XP 획득",
            inline=True
        )
        embed.add_field(
            name="🎯 승률",
            value=f"1/{len(self.participants)} ({100/len(self.participants):.1f}%)",
            inline=True
        )
        embed.set_footer(text="버튼을 눌러 참가하세요!")
        
        try:
            await interaction.edit_original_response(embed=embed, view=self)
        except Exception:
            pass

    async def on_timeout(self):
        """타임아웃 시 배틀 시작"""
        if not self.battle_started:
            self.battle_started = True
            await self.start_battle()

    async def start_battle(self):
        """배틀 시작 및 결과 처리"""
        if len(self.participants) < 1:
            # 참여자가 없는 경우
            embed = discord.Embed(
                title="❌ 배틀 취소",
                description="참여자가 없어 배틀이 취소되었습니다",
                color=discord.Color.grey()
            )
            try:
                # 원본 메시지를 찾아서 업데이트
                # 이 부분은 View를 사용하는 메시지에서 처리하도록 수정 필요
                pass
            except Exception:
                pass
            return
        
        # 승자 선정
        winner_id = random.choice(list(self.participants))
        total_prize = self.bet_amount * len(self.participants)
        
        # 데이터 처리
        data = await self.cog.data_manager.get_data()
        
        # 모든 참가자에게서 배팅 XP 차감
        for uid in self.participants:
            ensure_user(uid)
            data["users"][uid]["xp"] -= self.bet_amount
            if data["users"][uid]["xp"] < 0:
                data["users"][uid]["xp"] = 0
        
        # 승자에게 상금 지급
        leveling_cog = self.cog.bot.get_cog('Leveling')
        if leveling_cog:
            await leveling_cog.add_xp(winner_id, total_prize)
        else:
            data["users"][winner_id]["xp"] += total_prize
        
        await self.cog.data_manager.save_data()
        
        # 배틀 기록
        await self.cog.log_battle_result(winner_id, list(self.participants), self.bet_amount, total_prize)


class Battle(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data_manager = DataManager()

    @app_commands.command(name="배틀")
    @app_commands.describe(amount="배팅할 XP (미입력 시 랜덤)")
    async def battle(self, interaction: discord.Interaction, amount: int = None):
        """전투형 배틀 시작"""
        uid = str(interaction.user.id)
        
        # 배팅 금액 결정
        if amount is None:
            amount = random.randint(Config.MIN_BATTLE_BET, Config.MAX_BATTLE_BET)
        
        # 입력값 검증
        if amount < Config.MIN_BATTLE_BET:
            await interaction.response.send_message(
                f"❌ 최소 배팅 금액은 {Config.MIN_BATTLE_BET:,} XP입니다",
                ephemeral=True
            )
            return
        
        if amount > Config.MAX_BATTLE_BET:
            await interaction.response.send_message(
                f"❌ 최대 배팅 금액은 {Config.MAX_BATTLE_BET:,} XP입니다",
                ephemeral=True
            )
            return
        
        # 유저 데이터 확인
        data = await self.data_manager.get_data()
        ensure_user(uid)
        
        if data["users"][uid]["xp"] < amount:
            await interaction.response.send_message(
                f"❌ 배팅에 필요한 {amount:,} XP가 부족합니다\n" +
                f"현재 보유: {data['users'][uid]['xp']:,} XP",
                ephemeral=True
            )
            return
        
        # 배틀 임베드 생성
        embed = discord.Embed(
            title="⚔️ 전투형 배틀",
            description=f"**배팅 XP:** {amount:,} XP\n" +
                       f"**참여자:** 0명\n" +
                       f"**참가 시간:** {Config.BATTLE_JOIN_TIME}초",
            color=discord.Color.red()
        )
        embed.add_field(
            name="📋 규칙",
            value="• 선착순 참가\n• 승자 독식\n• 패배 시 배팅 XP 손실",
            inline=True
        )
        embed.add_field(
            name="🎯 개최자",
            value=interaction.user.mention,
            inline=True
        )
        embed.set_footer(text="버튼을 눌러 참가하세요!")
        
        # 뷰 생성 및 전송
        view = BattleView(amount, self, uid)
        
        await interaction.response.send_message(embed=embed, view=view)
        
        # 타임아웃 후 배틀 시작
        await asyncio.sleep(Config.BATTLE_JOIN_TIME)
        
        if not view.battle_started:
            view.battle_started = True
            await self.process_battle_result(interaction, view)

    async def process_battle_result(self, interaction: discord.Interaction, view: BattleView):
        """배틀 결과 처리 및 공지"""
        participants = list(view.participants)
        
        if len(participants) == 0:
            # 참여자가 없는 경우
            embed = discord.Embed(
                title="❌ 배틀 취소",
                description="참여자가 없어 배틀이 취소되었습니다",
                color=discord.Color.grey()
            )
            
            # 버튼 비활성화
            for item in view.children:
                item.disabled = True
            
            await interaction.edit_original_response(embed=embed, view=view)
            return
        
        # 승자 선정
        winner_id = random.choice(participants)
        total_prize = view.bet_amount * len(participants)
        
        # 데이터 처리
        data = await self.data_manager.get_data()
        
        # 모든 참가자에게서 배팅 XP 차감
        for uid in participants:
            ensure_user(uid)
            data["users"][uid]["xp"] -= view.bet_amount
            if data["users"][uid]["xp"] < 0:
                data["users"][uid]["xp"] = 0
        
        # 승자에게 상금 지급 (레벨업 포함)
        leveling_cog = self.bot.get_cog('Leveling')
        if leveling_cog:
            await leveling_cog.add_xp(winner_id, total_prize, guild=interaction.guild)
        else:
            data["users"][winner_id]["xp"] += total_prize
        
        await self.data_manager.save_data()
        
        # 결과 공지
        try:
            winner_user = await self.bot.fetch_user(int(winner_id))
            winner_mention = winner_user.mention
            winner_name = winner_user.name
        except Exception:
            winner_mention = f"<@{winner_id}>"
            winner_name = "알 수 없는 유저"
        
        # 패자 목록 생성
        losers = [uid for uid in participants if uid != winner_id]
        loser_mentions = []
        for uid in losers[:10]:  # 최대 10명만 표시
            try:
                user = await self.bot.fetch_user(int(uid))
                loser_mentions.append(user.mention)
            except Exception:
                loser_mentions.append(f"<@{uid}>")
        
        if len(losers) > 10:
            loser_text = ", ".join(loser_mentions) + f" 외 {len(losers)-10}명"
        else:
            loser_text = ", ".join(loser_mentions) if loser_mentions else "없음"
        
        # 결과 임베드
        result_embed = discord.Embed(
            title="⚔️ 배틀 결과",
            color=discord.Color.gold()
        )
        result_embed.add_field(
            name="🏆 승자",
            value=f"{winner_mention}\n+{total_prize:,} XP 획득",
            inline=False
        )
        result_embed.add_field(
            name="💀 패자",
            value=f"{loser_text}\n각자 -{view.bet_amount:,} XP 손실",
            inline=False
        )
        result_embed.add_field(
            name="📊 배틀 정보",
            value=f"참여자: {len(participants)}명\n배팅 금액: {view.bet_amount:,} XP\n총 상금: {total_prize:,} XP",
            inline=False
        )
        
        # 버튼 비활성화
        for item in view.children:
            item.disabled = True
        
        await interaction.edit_original_response(embed=result_embed, view=view)
        
        # 배틀 기록 저장
        await self.log_battle_result(winner_id, participants, view.bet_amount, total_prize)

    async def log_battle_result(self, winner_id: str, participants: list, bet_amount: int, total_prize: int):
        """배틀 결과 기록"""
        data = await self.data_manager.get_data()
        
        if "battle_logs" not in data:
            data["battle_logs"] = []
        
        battle_log = {
            "winner": winner_id,
            "participants": participants,
            "bet_amount": bet_amount,
            "total_prize": total_prize,
            "timestamp": discord.utils.utcnow().isoformat(),
            "participant_count": len(participants)
        }
        
        data["battle_logs"].append(battle_log)
        
        # 로그 제한 (최대 1000개)
        if len(data["battle_logs"]) > 1000:
            data["battle_logs"] = data["battle_logs"][-1000:]
        
        await self.data_manager.save_data()

    @app_commands.command(name="배틀기록")
    @app_commands.describe(member="조회할 유저 (선택)", 페이지="페이지 번호")
    async def battle_logs(self, interaction: discord.Interaction, member: discord.Member = None, 페이지: int = 1):
        """배틀 기록 조회"""
        data = await self.data_manager.get_data()
        logs = data.get("battle_logs", [])
        
        # 특정 유저 필터링
        if member:
            uid = str(member.id)
            filtered_logs = [log for log in logs if uid in log.get("participants", [])]
        else:
            filtered_logs = logs
        
        if not filtered_logs:
            target_name = f"{member.display_name}의 " if member else ""
            await interaction.response.send_message(
                f"❌ {target_name}배틀 기록이 없습니다",
                ephemeral=True
            )
            return
        
        # 페이지네이션
        logs_per_page = 5
        max_page = (len(filtered_logs) + logs_per_page - 1) // logs_per_page
        페이지 = max(1, min(페이지, max_page))
        
        start_idx = (페이지 - 1) * logs_per_page
        end_idx = start_idx + logs_per_page
        page_logs = filtered_logs[start_idx:end_idx]
        
        embed = discord.Embed(
            title="⚔️ 배틀 기록",
            color=discord.Color.red()
        )
        
        if member:
            embed.description = f"{member.display_name}님의 배틀 기록"
        
        for i, log in enumerate(page_logs, start=start_idx + 1):
            try:
                winner = await self.bot.fetch_user(int(log["winner"]))
                winner_name = winner.name
            except Exception:
                winner_name = "알 수 없는 유저"
            
            embed.add_field(
                name=f"#{i} 배틀",
                value=f"승자: {winner_name}\n" +
                      f"참여자: {log['participant_count']}명\n" +
                      f"상금: {log['total_prize']:,} XP",
                inline=True
            )
        
        embed.set_footer(text=f"페이지 {페이지}/{max_page} | 총 {len(filtered_logs)}개 기록")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    """Cog 설정 함수"""
    await bot.add_cog(Battle(bot))