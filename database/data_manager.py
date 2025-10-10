"""
데이터베이스 관리 모듈
JSON 파일 기반 데이터 저장 및 관리를 담당합니다.
"""
import json
import os
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime
import logging

from config import DATA_FILE, DEFAULT_DATA_STRUCTURE, DEFAULT_USER_DATA, DEFAULT_GUILD_DATA, KST, XP_HISTORY_LIMIT

logger = logging.getLogger(__name__)


class DataManager:
    """데이터 관리 클래스"""
    
    _instance: Optional["DataManager"] = None
    
    def __new__(cls):
        """싱글톤 인스턴스 생성"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        # 이미 초기화된 경우 재실행 방지
        if getattr(self, "_initialized", False):
            return
        
        self.data: Dict[str, Any] = {}
        self._save_lock = asyncio.Lock()
        self.load_data()
        self._initialized = True
    
    def load_data(self) -> None:
        """데이터 파일 로드"""
        try:
            if os.path.exists(DATA_FILE):
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
                logger.info(f"데이터 파일 로드 완료: {DATA_FILE}")
            else:
                self.data = DEFAULT_DATA_STRUCTURE.copy()
                logger.info("새 데이터 구조 생성")
                
            # 데이터 구조 업데이트 (기존 데이터와 새 구조 병합)
            self._update_data_structure()
                
        except Exception as e:
            logger.error(f"데이터 로드 실패: {e}")
            self.data = DEFAULT_DATA_STRUCTURE.copy()
    
    def _update_data_structure(self) -> None:
        """기존 데이터에 새로운 필드 추가"""
        for key, default_value in DEFAULT_DATA_STRUCTURE.items():
            if key not in self.data:
                self.data[key] = default_value
    
    async def save_data(self) -> None:
        """데이터 파일 저장 (비동기, 락 사용)"""
        async with self._save_lock:
            try:
                with open(DATA_FILE, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False, indent=4)
                logger.debug("데이터 저장 완료")
            except Exception as e:
                logger.error(f"데이터 저장 실패: {e}")
    
    async def get_data(self) -> Dict[str, Any]:
        """데이터 반환 (비동기 호환성을 위한 메서드)"""
        return self.data
    
    def user_exists(self, user_id: str) -> bool:
        """유저 데이터 존재 여부 확인"""
        return user_id in self.data["users"]
    
    def create_user(self, user_id: str, user_data: Dict[str, Any]) -> None:
        """새 유저 생성"""
        self.data["users"][user_id] = user_data
    
    def ensure_user(self, user_id: str) -> None:
        """유저 데이터 초기화"""
        if user_id not in self.data["users"]:
            self.data["users"][user_id] = DEFAULT_USER_DATA.copy()
    
    def ensure_guild(self, guild_id: str) -> None:
        """길드 데이터 초기화"""
        if guild_id not in self.data["guilds"]:
            self.data["guilds"][guild_id] = DEFAULT_GUILD_DATA.copy()
    
    def get_user_data(self, user_id: str) -> Dict[str, Any]:
        """유저 데이터 가져오기"""
        self.ensure_user(user_id)
        return self.data["users"][user_id]
    
    def get_guild_data(self, guild_id: str) -> Dict[str, Any]:
        """길드 데이터 가져오기"""
        self.ensure_guild(guild_id)
        return self.data["guilds"][guild_id]
    
    async def add_xp_history(self, user_id: str, amount: int) -> None:
        """XP 히스토리 추가"""
        self.ensure_user(user_id)
        user_data = self.data["users"][user_id]
        
        # 시간과 XP 기록 추가
        now = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")
        user_data["xp_history"].append({"amount": amount, "time": now})
        
        # 히스토리 개수 제한
        if len(user_data["xp_history"]) > XP_HISTORY_LIMIT:
            user_data["xp_history"] = user_data["xp_history"][-XP_HISTORY_LIMIT:]
        
        await self.save_data()
    
    async def add_gift_log(self, from_user: str, to_user: str, amount: int) -> None:
        """선물 로그 추가"""
        import time
        log_entry = {
            "from": from_user,
            "to": to_user,
            "amount": amount,
            "ts": int(time.time())
        }
        self.data["gift_logs"].append(log_entry)
        await self.save_data()
    
    def get_all_users_sorted_by_xp(self) -> list:
        """총 XP 기준으로 정렬된 유저 리스트 반환"""
        from config import calculate_xp_for_level
        
        def total_xp_for_user(user_data):
            level = user_data.get("level", 1)
            xp = user_data.get("xp", 0)
            total = 0
            for L in range(1, level):
                total += calculate_xp_for_level(L)
            total += xp
            return total
        
        users_scores = [
            (uid, total_xp_for_user(udata), udata.get("level", 1))
            for uid, udata in self.data["users"].items()
        ]
        return sorted(users_scores, key=lambda x: x[1], reverse=True)
    
    def is_treasure_allowed_user(self, user_id: str) -> bool:
        """보물상자 생성 권한 체크"""
        return user_id in self.data.get("treasure_allowed_users", [])
    
    async def add_treasure_allowed_user(self, user_id: str) -> bool:
        """보물상자 생성 권한 추가"""
        if user_id not in self.data["treasure_allowed_users"]:
            self.data["treasure_allowed_users"].append(user_id)
            await self.save_data()
            return True
        return False
    
    async def remove_treasure_allowed_user(self, user_id: str) -> bool:
        """보물상자 생성 권한 제거"""
        if user_id in self.data["treasure_allowed_users"]:
            self.data["treasure_allowed_users"].remove(user_id)
            await self.save_data()
            return True
        return False
    
    async def reset_daily_gifts(self) -> None:
        """일일 선물 횟수 초기화"""
        for user_id in self.data["users"]:
            self.data["users"][user_id]["gifts_today"] = 0
        await self.save_data()
        logger.info("일일 선물 횟수 초기화 완료")


# 전역 데이터 관리자 인스턴스
data_manager = DataManager()
