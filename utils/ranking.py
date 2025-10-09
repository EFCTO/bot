"""
랭킹 시스템 관련 유틸리티
"""
import discord
from typing import Dict, List
import logging

from config import RANKING_TIERS
from database import data_manager

logger = logging.getLogger(__name__)


async def update_ranking_roles(guild: discord.Guild) -> None:
    """랭킹 역할 자동 업데이트"""
    try:
        # 랭킹 역할 설정 가져오기
        ranking_roles = data_manager.data.get("ranking_roles", {})
        if not ranking_roles:
            return
        
        # 유저별 총 XP로 정렬
        all_users = data_manager.get_all_users_sorted_by_xp()
        
        # 각 티어별 할당할 유저 목록
        assigned_users: Dict[str, List[discord.Member]] = {
            tier: [] for tier in RANKING_TIERS.keys()
        }
        
        # 상위 유저들을 각 티어에 배정
        for idx, (user_id, total_xp, level) in enumerate(all_users):
            member = guild.get_member(int(user_id))
            if not member:
                continue
            
            # 각 티어 범위에 포함되는지 체크
            for tier, limit in RANKING_TIERS.items():
                if idx < limit:
                    assigned_users[tier].append(member)
        
        # 각 랭킹 역할 업데이트
        for tier, role_id in ranking_roles.items():
            if not role_id or tier not in assigned_users:
                continue
            
            role = guild.get_role(int(role_id))
            if not role:
                logger.warning(f"랭킹 역할 {tier} (ID: {role_id})를 찾을 수 없습니다")
                continue
            
            # 현재 역할을 가진 멤버들
            current_members = set(role.members)
            # 새로 배정받을 멤버들
            new_members = set(assigned_users[tier])
            
            # 역할 제거 (더 이상 해당 티어가 아닌 멤버)
            to_remove = current_members - new_members
            for member in to_remove:
                try:
                    await member.remove_roles(role, reason="랭킹 변동")
                    logger.info(f"{member.display_name}에게서 {tier} 역할 제거")
                except Exception as e:
                    logger.error(f"{member.display_name} 역할 제거 실패: {e}")
            
            # 역할 추가 (새로 해당 티어에 진입한 멤버)
            to_add = new_members - current_members
            for member in to_add:
                try:
                    await member.add_roles(role, reason="랭킹 변동")
                    logger.info(f"{member.display_name}에게 {tier} 역할 추가")
                except Exception as e:
                    logger.error(f"{member.display_name} 역할 추가 실패: {e}")
                    
    except Exception as e:
        logger.error(f"랭킹 역할 업데이트 실패: {e}")


async def set_ranking_role(tier: str, role: discord.Role) -> bool:
    """랭킹 역할 설정"""
    if tier not in RANKING_TIERS:
        return False
    
    data_manager.data["ranking_roles"][tier] = role.id
    await data_manager.save_data()
    return True


def get_ranking_embed(guild: discord.Guild, limit: int = 10) -> discord.Embed:
    """랭킹 임베드 생성"""
    all_users = data_manager.get_all_users_sorted_by_xp()
    
    embed = discord.Embed(
        title=f"🏆 서버 TOP {limit} 랭킹",
        color=discord.Color.gold()
    )
    
    # 상위 유저들 표시
    for i, (user_id, total_xp, level) in enumerate(all_users[:limit], start=1):
        try:
            member = guild.get_member(int(user_id))
            if member:
                # 랭킹 아이콘
                rank_icon = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"{i}."
                
                embed.add_field(
                    name=f"{rank_icon} {member.display_name}",
                    value=f"레벨: {level} | 총 XP: {total_xp:,}",
                    inline=False
                )
        except Exception:
            continue
    
    return embed