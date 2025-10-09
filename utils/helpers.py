"""
유틸리티 헬퍼 함수들
"""
import time
import random
from typing import Tuple, Optional
import discord
from datetime import datetime

from config import KST, XP_COOLDOWN, MAX_XP_PER_MESSAGE, calculate_xp_for_level, DEFAULT_USER_DATA
from database import data_manager


def ensure_user(user_id: str, data: Optional[dict] = None) -> None:
    """유저 데이터가 없으면 기본값으로 생성"""
    if data is not None:
        users = data.setdefault("users", {})
        if user_id not in users:
            users[user_id] = DEFAULT_USER_DATA.copy()

    if not data_manager.user_exists(user_id):
        data_manager.create_user(user_id, DEFAULT_USER_DATA.copy())


def calculate_message_xp(content: str) -> int:
    """메시지 내용에 따른 XP 계산"""
    length = len(content)
    xp = 0
    
    if length < 15:
        xp = length // 2
    elif length < 20:
        xp = (length - 10) * 2
    else:
        xp = (length - 15) ** 2
    
    return min(xp, MAX_XP_PER_MESSAGE)


async def add_user_xp(user_id: str, amount: int, guild: Optional[discord.Guild] = None) -> bool:
    """
    유저에게 XP 추가
    Returns: 레벨업 여부
    """
    data_manager.ensure_user(user_id)
    user_data = data_manager.get_user_data(user_id)
    
    # XP 추가 (음수 허용하지만 최종 XP는 0 이상 유지)
    user_data["xp"] += amount
    if user_data["xp"] < 0:
        user_data["xp"] = 0
    
    # XP 히스토리 추가
    await data_manager.add_xp_history(user_id, amount)
    
    # 레벨업 체크
    leveled_up = False
    while user_data["xp"] >= calculate_xp_for_level(user_data["level"]):
        needed_xp = calculate_xp_for_level(user_data["level"])
        user_data["xp"] -= needed_xp
        user_data["level"] += 1
        leveled_up = True
    
    await data_manager.save_data()
    
    # 랭킹 역할 업데이트 (비동기)
    if guild and leveled_up:
        from utils.ranking import update_ranking_roles
        # 백그라운드 태스크로 실행
        import asyncio
        asyncio.create_task(update_ranking_roles(guild))
    
    return leveled_up


def can_gain_xp(user_id: str) -> bool:
    """XP 획득 쿨타임 체크"""
    user_data = data_manager.get_user_data(user_id)
    now = int(time.time())
    return now - user_data.get("last_xp_time", 0) >= XP_COOLDOWN


def update_xp_time(user_id: str) -> None:
    """XP 획득 시간 업데이트"""
    user_data = data_manager.get_user_data(user_id)
    user_data["last_xp_time"] = int(time.time())


def calculate_total_xp(user_data: dict) -> int:
    """유저의 총 XP 계산"""
    level = user_data.get("level", 1)
    current_xp = user_data.get("xp", 0)
    
    total = 0
    for L in range(1, level):
        total += calculate_xp_for_level(L)
    total += current_xp
    
    return total


def get_user_rank(user_id: str) -> Tuple[int, int]:
    """
    유저의 랭킹과 다음 랭커와의 XP 차이 반환
    Returns: (순위, 다음 랭커와의 XP 차이)
    """
    all_users = data_manager.get_all_users_sorted_by_xp()
    
    user_rank = 0
    next_gap = 0
    
    for idx, (uid, total_xp, level) in enumerate(all_users, start=1):
        if uid == user_id:
            user_rank = idx
            if idx > 1:
                next_gap = all_users[idx-2][1] - total_xp
            break
    
    return user_rank, next_gap


async def send_levelup_notification(user: discord.Member, new_level: int, guild: discord.Guild) -> None:
    """레벨업 알림 전송"""
    guild_data = data_manager.get_guild_data(str(guild.id))
    log_channel_id = guild_data.get("levelup_log_channel")
    
    if log_channel_id:
        channel = guild.get_channel(log_channel_id)
        if channel:
            embed = discord.Embed(
                title="🎉 레벨업!",
                description=f"{user.mention}님이 **레벨 {new_level}**이 되었습니다!",
                color=discord.Color.gold(),
                timestamp=datetime.now(KST)
            )
            embed.set_thumbnail(url=user.avatar.url if user.avatar else user.default_avatar.url)
            await channel.send(embed=embed)


def format_user_info_embed(user: discord.Member, user_data: dict) -> discord.Embed:
    """유저 정보 임베드 생성"""
    level = user_data["level"]
    current_xp = user_data["xp"]
    needed_xp = calculate_xp_for_level(level)
    total_xp = calculate_total_xp(user_data)
    
    rank, next_gap = get_user_rank(str(user.id))
    
    embed = discord.Embed(
        title=f"{user.display_name} | 레벨 {level}",
        description=f"다음 레벨까지: {needed_xp - current_xp} XP",
        color=discord.Color.blue()
    )
    
    embed.add_field(name="현재 XP", value=f"{current_xp} / {needed_xp}", inline=True)
    embed.add_field(name="총 XP", value=str(total_xp), inline=True)
    embed.add_field(name="랭킹", value=f"{rank}위", inline=False)
    
    if next_gap > 0:
        embed.add_field(name="다음 랭커와 차이", value=f"{next_gap} XP", inline=False)
    else:
        embed.add_field(name="다음 랭커와 차이", value="현재 1위", inline=False)
    
    embed.set_thumbnail(url=user.avatar.url if user.avatar else user.default_avatar.url)
    embed.timestamp = datetime.now(KST)
    
    return embed
