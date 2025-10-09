"""
TarakBot 설정 파일
모든 상수, 설정값, 환경변수를 관리합니다.
"""
import os
from datetime import timezone, timedelta
from dotenv import load_dotenv

# 환경변수 로드
load_dotenv()

# ==================== 봇 기본 설정 ====================
BOT_PREFIX = "/"
DATA_FILE = "data.json"

# 한국 시간대
KST = timezone(timedelta(hours=9))

# ==================== 기본 데이터 구조 ====================
DEFAULT_USER_DATA = {
    "level": 1,
    "xp": 0,
    "warnings": 0,
    "daily_gifts_used": 0,
    "last_gift_date": None,
    "last_xp_time": 0
}

DEFAULT_GUILD_DATA = {
    "ranking_roles": {},  # tier: role_id
    "event_managers": [],  # role_ids
    "treasure_managers": [],  # user_ids
    "warning_roles": {}  # level: role_id
}

DEFAULT_DATA_STRUCTURE = {
    "users": {},
    "guilds": {},
    "xp_history": {},
    "treasure_allowed_users": [],
    "events": {},
    "battles": {},
    "daily_reset_date": None
}

# ==================== 경험치 시스템 설정 ====================
XP_COOLDOWN = 10  # 유저별 XP 획득 쿨타임 (초)
MAX_XP_PER_MESSAGE = 100  # 메시지당 최대 XP
XP_HISTORY_LIMIT = 2000  # 유저별 XP 히스토리 최대 저장 개수

# 선물 시스템
MAX_GIFT = 1000  # 한 번에 선물 가능한 최대 XP
MAX_GIFT_PER_DAY = 2  # 하루 최대 선물 횟수

# 보물상자 시스템
TREASURE_LEVELS = ["일반", "레어", "에픽", "레전더리", "꽝"]

# 배틀 시스템
MIN_BATTLE_BET = 10  # 최소 배팅 금액
MAX_BATTLE_BET = 10000  # 최대 배팅 금액
BATTLE_JOIN_TIME = 30  # 배틀 참가 시간 (초)

# 보물상자별 XP 범위
TREASURE_XP_RANGES = {
    "일반": (100, 300),
    "레어": (200, 500),
    "에픽": lambda level: level * 200,  # 레벨 의존적
    "레전더리": lambda level: level * 500,  # 레벨 의존적
    "꽝": (-400, -100)  # 마이너스 XP
}

# ==================== 랭킹 시스템 설정 ====================
RANKING_TIERS = {
    "top1": 1,
    "top3": 3,
    "top5": 5,
    "top10": 10
}

# ==================== 레벨 시스템 설정 ====================
def calculate_xp_for_level(level: int) -> int:
    """레벨별 필요 XP 계산 함수"""
    if level <= 30:
        return level**2 + level*100
    else:
        # 30레벨 이후는 더 많은 XP 필요
        base = 30**2 + 30*100
        for l in range(31, level+1):
            base += (l-30)**2 * 10
        return base

def calculate_level_from_xp(xp: int) -> int:
    """XP로부터 레벨 계산"""
    if xp <= 0:
        return 1
    
    # 이진 탐색으로 레벨 찾기
    left, right = 1, 1000
    while left < right:
        mid = (left + right + 1) // 2
        if calculate_xp_for_level(mid) <= xp:
            left = mid
        else:
            right = mid - 1
    
    return left

# ==================== 경고 시스템 설정 ====================
# 역할 매핑 - 실제 역할 ID로 수정 필요
WARNING_ROLE_MAP = {
    "주의": 123456789012345678,
    "경고1": 123456789012345678,
    "경고2": 123456789012345678,
    "경고3": 123456789012345678
}

# ==================== 환경변수 ====================
# ==================== 봇 토큰 가져오기 ====================
def get_bot_token() -> str:
    """환경변수에서 봇 토큰 가져오기"""
    token = os.getenv("DISCORD_BOT_TOKEN")
    if not token:
        raise ValueError("DISCORD_BOT_TOKEN이 환경변수에 설정되지 않았습니다.")
    return token

# ==================== Config 클래스 ====================
class Config:
    """설정 값들을 관리하는 클래스"""
    XP_COOLDOWN = XP_COOLDOWN
    MAX_XP_PER_MESSAGE = MAX_XP_PER_MESSAGE
    XP_HISTORY_LIMIT = XP_HISTORY_LIMIT
    MAX_GIFT = MAX_GIFT
    MAX_GIFT_PER_DAY = MAX_GIFT_PER_DAY
    TREASURE_LEVELS = TREASURE_LEVELS
    MIN_BATTLE_BET = MIN_BATTLE_BET
    MAX_BATTLE_BET = MAX_BATTLE_BET
    BATTLE_JOIN_TIME = BATTLE_JOIN_TIME
    TREASURE_XP_RANGES = TREASURE_XP_RANGES
    RANKING_TIERS = RANKING_TIERS
    
    @staticmethod
    def calculate_xp_for_level(level: int) -> int:
        return calculate_xp_for_level(level)
    
    @staticmethod
    def calculate_level_from_xp(xp: int) -> int:
        return calculate_level_from_xp(xp)

# ==================== 기본 데이터 구조 ====================
DEFAULT_USER_DATA = {
    "xp": 0,
    "level": 1,
    "last_xp_time": 0,
    "weekly_xp": 0,
    "gifts_today": 0,
    "warnings": [],
    "xp_history": []
}

DEFAULT_GUILD_DATA = {
    "levelup_log_channel": None,
    "event_admin_role": None
}

DEFAULT_DATA_STRUCTURE = {
    "users": {},
    "guilds": {},
    "blacklist_channels": [],
    "blacklist_categories": [],
    "treasure_allowed_users": [],
    "ranking_roles": {"top10": None, "top5": None, "top3": None, "top1": None},
    "warnings": {},
    "gift_logs": [],
    "treasure_events": {},
    "event_roles": {}
}