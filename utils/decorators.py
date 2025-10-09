"""
권한 체크 및 기타 데코레이터들
"""
import functools
from discord import app_commands
import discord


def is_owner():
    """봇 소유자 체크 데코레이터"""
    async def predicate(interaction: discord.Interaction) -> bool:
        return await interaction.client.is_owner(interaction.user)
    return app_commands.check(predicate)


def has_admin_permissions():
    """관리자 권한 체크 데코레이터"""
    async def predicate(interaction: discord.Interaction) -> bool:
        return interaction.user.guild_permissions.administrator
    return app_commands.check(predicate)


def has_event_admin_role():
    """이벤트 관리자 역할 체크 데코레이터"""
    async def predicate(interaction: discord.Interaction) -> bool:
        from database import data_manager
        
        guild_data = data_manager.get_guild_data(str(interaction.guild.id))
        admin_role_id = guild_data.get("event_admin_role")
        
        if not admin_role_id:
            return False
            
        return any(role.id == admin_role_id for role in interaction.user.roles)
    
    return app_commands.check(predicate)