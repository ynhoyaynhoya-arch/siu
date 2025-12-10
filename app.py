#!/usr/bin/env python3
"""
사이버 배틀 아레나 v4.0 - Python Flask 서버
실시간 멀티플레이어 탄막 전투 게임
"""

from flask import Flask, render_template, request, jsonify, session
from flask_socketio import SocketIO, emit, join_room, leave_room, rooms
import json
import time
import random
import threading
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Any
import uuid
from datetime import datetime, timedelta

app = Flask(__name__)
app.config['SECRET_KEY'] = 'cyber_battle_arena_secret_key_2024'
socketio = SocketIO(app, cors_allowed_origins="*")

# ===== 데이터 구조 정의 =====

@dataclass
class Player:
    """플레이어 데이터 클래스"""
    id: str
    name: str
    points: int = 1000
    job: str = 'warrior'
    hp: int = 100
    max_hp: int = 100
    attack: int = 25
    defense: int = 15
    speed: int = 60
    wins: int = 0
    losses: int = 0
    level: int = 1
    status: str = 'online'  # online, in_battle, matchmaking, offline
    current_room: Optional[str] = None
    equipped_weapon: Optional[Dict] = None
    owned_weapons: List[Dict] = None
    last_active: float = 0
    socket_id: Optional[str] = None
    platform: str = 'web'  # web, mobile, desktop
    
    def __post_init__(self):
        if self.owned_weapons is None:
            self.owned_weapons = [
                {
                    'id': 'basic_sword_001',
                    'name': '기본 검',
                    'type': 'sword',
                    'level': 0,
                    'base_attack': 15,
                    'skills': ['swordSlash', 'swordCross', 'swordSpin']
                }
            ]
        if self.equipped_weapon is None:
            self.equipped_weapon = self.owned_weapons[0] if self.owned_weapons else None
        self.last_active = time.time()

@dataclass
class BattleRoom:
    """전투방 데이터 클래스"""
    id: str
    name: str
    host_id: str
    players: List[str]
    max_players: int = 2
    status: str = 'waiting'  # waiting, in_battle, finished
    current_turn: Optional[str] = None
    battle_data: Optional[Dict] = None
    created_at: float = 0
    
    def __post_init__(self):
        if self.created_at == 0:
            self.created_at = time.time()

@dataclass
class Bullet:
    """탄막 데이터 클래스"""
    id: str
    x: float
    y: float
    target_x: float
    target_y: float
    speed: float
    damage: int
    bullet_type: str
    pattern: str
    created_at: float
    owner: str
    
    def __post_init__(self):
        if self.created_at == 0:
            self.created_at = time.time()

# ===== 무기 스킬 데이터 =====

WEAPON_SKILLS = {
    # 기본 검 스킬
    'swordSlash': {
        'name': '⚔️ 검 내리치기',
        'speed': 75,
        'damage': 35,
        'pattern': 'vertical_line',
        'difficulty': 3,
        'cooldown': 1000,
        'description': '빠른 수직 베기 - 직선 탄막'
    },
    'swordCross': {
        'name': '✂️ 십자 베기',
        'speed': 45,
        'damage': 60,
        'pattern': 'cross_pattern',
        'difficulty': 7,
        'cooldown': 2000,
        'description': '십자 모양 강력 공격 - 높은 난이도'
    },
    'swordSpin': {
        'name': '🌀 회전 베기',
        'speed': 60,
        'damage': 45,
        'pattern': 'circle_spin',
        'difficulty': 5,
        'cooldown': 1500,
        'description': '원형 회전 공격 - 중간 난이도'
    },
    'swordCombo': {
        'name': '⚡ 연속 베기',
        'speed': 90,
        'damage': 25,
        'pattern': 'multi_slash',
        'difficulty': 4,
        'cooldown': 800,
        'description': '빠른 연속 공격 - 다중 탄막'
    },
    'swordThrust': {
        'name': '➤ 돌진 찌르기',
        'speed': 85,
        'damage': 40,
        'pattern': 'dash_thrust',
        'difficulty': 3,
        'cooldown': 1200,
        'description': '직선 돌진 - 빠른 속도'
    },
    
    # 화염검 스킬
    'flameSlash': {
        'name': '🔥 화염 베기',
        'speed': 55,
        'damage': 70,
        'pattern': 'flame_wave',
        'difficulty': 6,
        'cooldown': 1800,
        'description': '화염 파동 - 폭발형 탄막'
    },
    'fireStorm': {
        'name': '🌪️ 화염 폭풍',
        'speed': 30,
        'damage': 120,
        'pattern': 'fire_tornado',
        'difficulty': 9,
        'cooldown': 3000,
        'description': '화염 토네이도 - 극한 난이도'
    },
    'infernoBlast': {
        'name': '💥 지옥불 폭발',
        'speed': 15,
        'damage': 180,
        'pattern': 'explosion_hell',
        'difficulty': 10,
        'cooldown': 5000,
        'description': '최강 폭발 공격 - 지옥 난이도'
    },
    
    # 혼돈 마법검 스킬
    'chaosStrike': {
        'name': '🌀 혼돈의 일격',
        'speed': 35,
        'damage': 100,
        'pattern': 'chaos_random',
        'difficulty': 9,
        'cooldown': 3500,
        'description': '무작위 혼돈 패턴 - 예측 불가'
    },
    'voidRip': {
        'name': '🕳️ 공허 절단',
        'speed': 25,
        'damage': 150,
        'pattern': 'void_tear',
        'difficulty': 10,
        'cooldown': 4000,
        'description': '공간 절단 - 최고 난이도'
    },
    'magicMissile': {
        'name': '🎯 마법 미사일',
        'speed': 80,
        'damage': 35,
        'pattern': 'homing_missiles',
        'difficulty': 3,
        'cooldown': 800,
        'description': '유도 미사일 - 추적형 탄막'
    },
    
    # 전설 무기 스킬
    'dragonBreath': {
        'name': '🐉 용의 숨결',
        'speed': 30,
        'damage': 150,
        'pattern': 'dragon_flame',
        'difficulty': 9,
        'cooldown': 4000,
        'description': '드래곤 브레스 - 화염 패턴'
    },
    'holyLight': {
        'name': '✨ 성스러운 빛',
        'speed': 45,
        'damage': 120,
        'pattern': 'holy_beam',
        'difficulty': 8,
        'cooldown': 3000,
        'description': '신성한 빛줄기 - 레이저형'
    },
    'soulHarvest': {
        'name': '👻 영혼 수확',
        'speed': 50,
        'damage': 110,
        'pattern': 'soul_spiral',
        'difficulty': 7,
        'cooldown': 2500,
        'description': '영혼 흡수 - 나선형 탄막'
    }
}

# 탄막 패턴 정의
BULLET_PATTERNS = {
    'vertical_line': {'bullets': 5, 'spread': 'line', 'speed': 3, 'type': 'normal', 'angle': 0},
    'cross_pattern': {'bullets': 8, 'spread': 'cross', 'speed': 2.5, 'type': 'normal', 'angle': 45},
    'circle_spin': {'bullets': 12, 'spread': 'circle', 'speed': 2, 'type': 'normal', 'angle': 360},
    'multi_slash': {'bullets': 15, 'spread': 'random', 'speed': 4, 'type': 'normal', 'angle': 180},
    'flame_wave': {'bullets': 10, 'spread': 'wave', 'speed': 2.5, 'type': 'explosive', 'angle': 120},
    'fire_tornado': {'bullets': 25, 'spread': 'spiral', 'speed': 1.5, 'type': 'explosive', 'angle': 720},
    'chaos_random': {'bullets': 20, 'spread': 'chaos', 'speed': 3, 'type': 'chaos', 'angle': 360},
    'homing_missiles': {'bullets': 6, 'spread': 'homing', 'speed': 2.5, 'type': 'homing', 'angle': 0},
    'dragon_flame': {'bullets': 30, 'spread': 'dragon', 'speed': 2.2, 'type': 'explosive', 'angle': 180},
    'holy_beam': {'bullets': 20, 'spread': 'beam', 'speed': 3, 'type': 'laser', 'angle': 0},
    'soul_spiral': {'bullets': 25, 'spread': 'soul', 'speed': 2.5, 'type': 'chaos', 'angle': 720}
}

# ===== 게임 상태 관리 =====

@dataclass
class MatchRequest:
    """대결신청 데이터 클래스"""
    id: str
    from_player_id: str
    to_player_id: str
    message: str
    created_at: float
    status: str = 'pending'  # pending, accepted, declined, expired
    
    def __post_init__(self):
        if self.created_at == 0:
            self.created_at = time.time()

@dataclass
class MatchmakingQueue:
    """매칭 대기열 데이터 클래스"""
    player_id: str
    skill_level: int
    preferred_mode: str  # casual, ranked, custom
    join_time: float
    platform: str  # mobile, desktop, web
    
    def __post_init__(self):
        if self.join_time == 0:
            self.join_time = time.time()

class GameState:
    """게임 상태 관리 클래스"""
    
    def __init__(self):
        self.players: Dict[str, Player] = {}
        self.rooms: Dict[str, BattleRoom] = {}
        self.active_battles: Dict[str, Dict] = {}
        self.admin_users: List[str] = []
        self.server_start_time = time.time()
        
        # 매칭 시스템 추가
        self.matchmaking_queue: List[MatchmakingQueue] = []
        self.match_requests: Dict[str, MatchRequest] = {}
        self.skill_ranges = {
            'beginner': (0, 5),
            'intermediate': (5, 15), 
            'advanced': (15, 50),
            'expert': (50, 999)
        }
        
        # 더미 데이터 생성
        self._create_dummy_data()
        
        # 시스템 스레드 시작
        self._start_cleanup_thread()
        self._start_matchmaking_thread()
        self._start_request_expiry_thread()
    
    def _create_dummy_data(self):
        """더미 플레이어 및 방 생성"""
        dummy_players = [
            ('bot1', '⚡ 스피드러너', 5, 12, 2500),
            ('bot2', '🔥 파이어마스터', 8, 25, 5000),
            ('bot3', '❄️ 아이스퀸', 3, 7, 1200),
            ('bot4', '⚡ 썬더로드', 12, 45, 8500),
        ]
        
        for player_id, name, level, wins, points in dummy_players:
            player = Player(
                id=player_id,
                name=name,
                level=level,
                wins=wins,
                points=points,
                status='online'
            )
            self.players[player_id] = player
    
    def _start_matchmaking_thread(self):
        """자동 매칭 스레드"""
        def auto_matchmaking():
            while True:
                try:
                    current_time = time.time()
                    
                    # 매칭 대기열에서 적합한 상대 찾기
                    matched_pairs = []
                    queue_copy = self.matchmaking_queue.copy()
                    
                    for i, player1 in enumerate(queue_copy):
                        if player1.player_id in [p[0].player_id for p in matched_pairs] + [p[1].player_id for p in matched_pairs]:
                            continue
                            
                        for j, player2 in enumerate(queue_copy[i+1:], i+1):
                            if player2.player_id in [p[0].player_id for p in matched_pairs] + [p[1].player_id for p in matched_pairs]:
                                continue
                                
                            # 매칭 조건 확인
                            if self._check_match_compatibility(player1, player2):
                                matched_pairs.append((player1, player2))
                                break
                    
                    # 매칭된 플레이어들 방 생성
                    for player1, player2 in matched_pairs:
                        room_name = f"자동매칭 {player1.player_id[:6]}vs{player2.player_id[:6]}"
                        room_id = self.create_room(room_name, player1.player_id)
                        
                        if room_id and self.join_room(player2.player_id, room_id):
                            # 대기열에서 제거
                            self.matchmaking_queue = [q for q in self.matchmaking_queue 
                                                    if q.player_id not in [player1.player_id, player2.player_id]]
                            
                            # 매칭 성공 알림
                            from app import socketio
                            
                            player1_data = self.get_player(player1.player_id)
                            player2_data = self.get_player(player2.player_id)
                            
                            if player1_data and player1_data.socket_id:
                                socketio.emit('match_found', {
                                    'room_id': room_id,
                                    'opponent': {
                                        'id': player2.player_id,
                                        'name': player2_data.name if player2_data else 'Unknown',
                                        'level': player2_data.level if player2_data else 1
                                    }
                                }, room=player1_data.socket_id)
                            
                            if player2_data and player2_data.socket_id:
                                socketio.emit('match_found', {
                                    'room_id': room_id,
                                    'opponent': {
                                        'id': player1.player_id,
                                        'name': player1_data.name if player1_data else 'Unknown',
                                        'level': player1_data.level if player1_data else 1
                                    }
                                }, room=player2_data.socket_id)
                    
                    # 오래된 대기열 정리 (5분 초과)
                    self.matchmaking_queue = [q for q in self.matchmaking_queue 
                                            if current_time - q.join_time < 300]
                    
                    time.sleep(2)  # 2초마다 매칭 시도
                except Exception as e:
                    print(f"매칭 스레드 오류: {e}")
        
        matchmaking_thread = threading.Thread(target=auto_matchmaking, daemon=True)
        matchmaking_thread.start()
    
    def _start_request_expiry_thread(self):
        """대결신청 만료 스레드"""
        def expire_requests():
            while True:
                try:
                    current_time = time.time()
                    expired_requests = []
                    
                    for req_id, request in self.match_requests.items():
                        if (current_time - request.created_at > 60 and  # 1분 후 만료
                            request.status == 'pending'):
                            expired_requests.append(req_id)
                    
                    # 만료된 요청 정리
                    for req_id in expired_requests:
                        request = self.match_requests[req_id]
                        request.status = 'expired'
                        
                        # 요청자에게 만료 알림
                        from_player = self.get_player(request.from_player_id)
                        if from_player and from_player.socket_id:
                            from app import socketio
                            socketio.emit('match_request_expired', {
                                'request_id': req_id,
                                'to_player_name': self.get_player(request.to_player_id).name if self.get_player(request.to_player_id) else 'Unknown'
                            }, room=from_player.socket_id)
                        
                        del self.match_requests[req_id]
                    
                    time.sleep(10)  # 10초마다 만료 검사
                except Exception as e:
                    print(f"요청 만료 스레드 오류: {e}")
        
        expiry_thread = threading.Thread(target=expire_requests, daemon=True)
        expiry_thread.start()
    
    def _check_match_compatibility(self, player1: MatchmakingQueue, player2: MatchmakingQueue) -> bool:
        """매칭 호환성 검사"""
        # 같은 모드인지 확인
        if player1.preferred_mode != player2.preferred_mode:
            return False
        
        # 스킬 레벨 차이 확인 (레벨 차이 10 이내)
        p1_data = self.get_player(player1.player_id)
        p2_data = self.get_player(player2.player_id)
        
        if p1_data and p2_data:
            level_diff = abs(p1_data.level - p2_data.level)
            if level_diff > 10:
                return False
            
            # 승률 차이도 고려 (승률 차이 30% 이내)
            p1_winrate = p1_data.wins / max(1, p1_data.wins + p1_data.losses)
            p2_winrate = p2_data.wins / max(1, p2_data.wins + p2_data.losses)
            
            if abs(p1_winrate - p2_winrate) > 0.3:
                return False
        
        # 대기 시간이 길수록 조건 완화
        wait_time = time.time() - max(player1.join_time, player2.join_time)
        if wait_time > 30:  # 30초 이상 대기시 조건 완화
            return True
        
        return True
    
    def join_matchmaking(self, player_id: str, mode: str = 'casual', platform: str = 'web') -> bool:
        """매칭 대기열 참가"""
        player = self.get_player(player_id)
        if not player:
            return False
        
        # 이미 대기열에 있는지 확인
        for queue_item in self.matchmaking_queue:
            if queue_item.player_id == player_id:
                return False
        
        # 대기열에 추가
        queue_item = MatchmakingQueue(
            player_id=player_id,
            skill_level=player.level,
            preferred_mode=mode,
            platform=platform
        )
        
        self.matchmaking_queue.append(queue_item)
        print(f"🎯 매칭 대기열 참가: {player.name} ({mode} 모드)")
        return True
    
    def leave_matchmaking(self, player_id: str) -> bool:
        """매칭 대기열 나가기"""
        original_length = len(self.matchmaking_queue)
        self.matchmaking_queue = [q for q in self.matchmaking_queue if q.player_id != player_id]
        
        if len(self.matchmaking_queue) < original_length:
            print(f"🚪 매칭 대기열 나가기: {player_id}")
            return True
        return False
    
    def send_match_request(self, from_player_id: str, to_player_id: str, message: str = '') -> Optional[str]:
        """대결신청 보내기"""
        if from_player_id == to_player_id:
            return None
        
        from_player = self.get_player(from_player_id)
        to_player = self.get_player(to_player_id)
        
        if not from_player or not to_player:
            return None
        
        if to_player.status == 'in_battle':
            return None
        
        # 기존 요청이 있는지 확인
        for request in self.match_requests.values():
            if (request.from_player_id == from_player_id and 
                request.to_player_id == to_player_id and 
                request.status == 'pending'):
                return None
        
        # 새 요청 생성
        request_id = f"req_{uuid.uuid4().hex[:8]}"
        request = MatchRequest(
            id=request_id,
            from_player_id=from_player_id,
            to_player_id=to_player_id,
            message=message or f"{from_player.name}님이 대결을 신청했습니다!"
        )
        
        self.match_requests[request_id] = request
        print(f"⚔️ 대결신청: {from_player.name} → {to_player.name}")
        return request_id
    
    def respond_match_request(self, request_id: str, accepted: bool) -> bool:
        """대결신청 응답"""
        if request_id not in self.match_requests:
            return False
        
        request = self.match_requests[request_id]
        if request.status != 'pending':
            return False
        
        if accepted:
            request.status = 'accepted'
            
            # 방 생성 후 두 플레이어 입장
            from_player = self.get_player(request.from_player_id)
            to_player = self.get_player(request.to_player_id)
            
            if from_player and to_player:
                room_name = f"{from_player.name} vs {to_player.name}"
                room_id = self.create_room(room_name, request.from_player_id)
                
                if room_id and self.join_room(request.to_player_id, room_id):
                    print(f"🏟️ 대결신청 수락: {room_name}")
                    return True
        else:
            request.status = 'declined'
        
        return True
    
    def get_match_requests_for_player(self, player_id: str) -> List[Dict]:
        """플레이어의 대결신청 목록 조회"""
        requests = []
        for request in self.match_requests.values():
            if request.to_player_id == player_id and request.status == 'pending':
                from_player = self.get_player(request.from_player_id)
                if from_player:
                    requests.append({
                        'id': request.id,
                        'from_player': {
                            'id': from_player.id,
                            'name': from_player.name,
                            'level': from_player.level,
                            'wins': from_player.wins
                        },
                        'message': request.message,
                        'created_at': request.created_at
                    })
        
        return requests
    
    def get_matchmaking_status(self) -> Dict:
        """매칭 시스템 상태 조회"""
        queue_by_mode = {}
        for queue_item in self.matchmaking_queue:
            mode = queue_item.preferred_mode
            if mode not in queue_by_mode:
                queue_by_mode[mode] = 0
            queue_by_mode[mode] += 1
        
        return {
            'total_queue': len(self.matchmaking_queue),
            'queue_by_mode': queue_by_mode,
            'active_requests': len([r for r in self.match_requests.values() if r.status == 'pending']),
            'avg_wait_time': self._get_average_wait_time()
        }
    
    def _get_average_wait_time(self) -> float:
        """평균 대기 시간 계산"""
        if not self.matchmaking_queue:
            return 0
        
        current_time = time.time()
        total_wait = sum(current_time - q.join_time for q in self.matchmaking_queue)
    def _start_cleanup_thread(self):
        """비활성 플레이어 정리 스레드"""
        def cleanup_inactive_players():
            while True:
                try:
                    current_time = time.time()
                    inactive_threshold = 300  # 5분
                    
                    inactive_players = []
                    for player_id, player in self.players.items():
                        if (current_time - player.last_active > inactive_threshold and 
                            not player_id.startswith('bot')):
                            inactive_players.append(player_id)
                    
                    for player_id in inactive_players:
                        self.remove_player(player_id)
                    
                    time.sleep(60)  # 1분마다 체크
                except Exception as e:
                    print(f"정리 스레드 오류: {e}")
        
        cleanup_thread = threading.Thread(target=cleanup_inactive_players, daemon=True)
        cleanup_thread.start()
        """비활성 플레이어 정리 스레드"""
        def cleanup_inactive_players():
            while True:
                try:
                    current_time = time.time()
                    inactive_threshold = 300  # 5분
                    
                    inactive_players = []
                    for player_id, player in self.players.items():
                        if (current_time - player.last_active > inactive_threshold and 
                            not player_id.startswith('bot')):
                            inactive_players.append(player_id)
                    
                    for player_id in inactive_players:
                        self.remove_player(player_id)
                    
                    time.sleep(60)  # 1분마다 체크
                except Exception as e:
                    print(f"정리 스레드 오류: {e}")
        
        cleanup_thread = threading.Thread(target=cleanup_inactive_players, daemon=True)
        cleanup_thread.start()
    
    def add_player(self, player: Player) -> bool:
        """플레이어 추가"""
        self.players[player.id] = player
        print(f"🎮 플레이어 추가: {player.name} ({player.id})")
        return True
    
    def remove_player(self, player_id: str) -> bool:
        """플레이어 제거"""
        if player_id in self.players:
            player = self.players[player_id]
            
            # 방에서 나가기
            if player.current_room:
                self.leave_room(player_id, player.current_room)
            
            del self.players[player_id]
            print(f"👋 플레이어 제거: {player.name} ({player_id})")
            return True
        return False
    
    def get_player(self, player_id: str) -> Optional[Player]:
        """플레이어 정보 조회"""
        return self.players.get(player_id)
    
    def update_player(self, player_id: str, **kwargs) -> bool:
        """플레이어 정보 업데이트"""
        if player_id in self.players:
            player = self.players[player_id]
            for key, value in kwargs.items():
                if hasattr(player, key):
                    setattr(player, key, value)
            player.last_active = time.time()
            return True
        return False
    
    def create_room(self, room_name: str, host_id: str) -> Optional[str]:
        """전투방 생성"""
        room_id = f"room_{uuid.uuid4().hex[:8]}"
        room = BattleRoom(
            id=room_id,
            name=room_name,
            host_id=host_id,
            players=[host_id]
        )
        
        self.rooms[room_id] = room
        
        # 플레이어의 현재 방 설정
        if host_id in self.players:
            self.players[host_id].current_room = room_id
        
        print(f"🏠 방 생성: {room_name} ({room_id}) by {host_id}")
        return room_id
    
    def join_room(self, player_id: str, room_id: str) -> bool:
        """방 입장"""
        if room_id not in self.rooms or player_id not in self.players:
            return False
        
        room = self.rooms[room_id]
        player = self.players[player_id]
        
        if len(room.players) >= room.max_players:
            return False
        
        if player_id not in room.players:
            room.players.append(player_id)
        
        player.current_room = room_id
        
        # 방이 가득 차면 전투 시작
        if len(room.players) == room.max_players and room.status == 'waiting':
            self.start_battle(room_id)
        
        print(f"🚪 방 입장: {player.name} → {room.name}")
        return True
    
    def leave_room(self, player_id: str, room_id: str) -> bool:
        """방 나가기"""
        if room_id not in self.rooms or player_id not in self.players:
            return False
        
        room = self.rooms[room_id]
        player = self.players[player_id]
        
        if player_id in room.players:
            room.players.remove(player_id)
        
        player.current_room = None
        
        # 방이 비어있으면 삭제
        if len(room.players) == 0:
            del self.rooms[room_id]
            print(f"🗑️ 빈 방 삭제: {room.name}")
        
        print(f"🚶 방 나가기: {player.name} ← {room.name}")
        return True
    
    def start_battle(self, room_id: str) -> bool:
        """전투 시작"""
        if room_id not in self.rooms:
            return False
        
        room = self.rooms[room_id]
        if len(room.players) != 2:
            return False
        
        room.status = 'in_battle'
        room.current_turn = random.choice(room.players)
        room.battle_data = {
            'turn_start_time': time.time(),
            'turn_duration': 15.0,  # 15초 턴
            'bullets': {},
            'player_positions': {
                room.players[0]: {'x': 400, 'y': 500},  # 하단
                room.players[1]: {'x': 400, 'y': 100}   # 상단
            },
            'player_hp': {
                room.players[0]: self.players[room.players[0]].hp,
                room.players[1]: self.players[room.players[1]].hp
            }
        }
        
        # 플레이어 상태 업데이트
        for player_id in room.players:
            if player_id in self.players:
                self.players[player_id].status = 'in_battle'
        
        self.active_battles[room_id] = room.battle_data
        
        print(f"⚔️ 전투 시작: {room.name} ({room_id})")
        return True
    
    def end_battle(self, room_id: str, winner_id: str) -> bool:
        """전투 종료"""
        if room_id not in self.rooms:
            return False
        
        room = self.rooms[room_id]
        room.status = 'finished'
        
        # 승리/패배 처리
        for player_id in room.players:
            if player_id in self.players:
                player = self.players[player_id]
                player.status = 'online'
                
                if player_id == winner_id:
                    player.wins += 1
                    player.points += 800
                else:
                    player.losses += 1
                    player.points = max(0, player.points - int(player.points * 0.1))
        
        # 전투 데이터 정리
        if room_id in self.active_battles:
            del self.active_battles[room_id]
        
        print(f"🏆 전투 종료: {room.name}, 승자: {winner_id}")
        return True
    
    def get_lobby_data(self) -> Dict:
        """로비 데이터 조회"""
        online_players = []
        for player in self.players.values():
            if player.status in ['online', 'in_battle']:
                online_players.append({
                    'id': player.id,
                    'name': player.name,
                    'level': player.level,
                    'wins': player.wins,
                    'status': player.status,
                    'points': player.points
                })
        
        active_rooms = []
        for room in self.rooms.values():
            active_rooms.append({
                'id': room.id,
                'name': room.name,
                'host_id': room.host_id,
                'player_count': len(room.players),
                'max_players': room.max_players,
                'status': room.status
            })
        
        return {
            'players': online_players,
            'rooms': active_rooms,
            'online_count': len(online_players),
            'battle_count': len([r for r in self.rooms.values() if r.status == 'in_battle'])
        }

# 전역 게임 상태
game_state = GameState()

# ===== Flask 라우트 =====

@app.route('/')
def index():
    """메인 페이지"""
    return render_template('index.html')

@app.route('/api/lobby')
def api_lobby():
    """로비 데이터 API"""
    return jsonify(game_state.get_lobby_data())

@app.route('/api/player/<player_id>')
def api_player(player_id):
    """플레이어 정보 API"""
    player = game_state.get_player(player_id)
    if player:
        return jsonify(asdict(player))
    return jsonify({'error': 'Player not found'}), 404

@app.route('/api/skills')
def api_skills():
    """스킬 정보 API"""
    return jsonify(WEAPON_SKILLS)

@app.route('/api/patterns')
def api_patterns():
    """탄막 패턴 API"""
    return jsonify(BULLET_PATTERNS)

# ===== Socket.IO 이벤트 =====

@socketio.on('connect')
def handle_connect():
    """클라이언트 연결"""
    print(f"🔌 클라이언트 연결: {request.sid}")
    emit('connected', {'status': 'success', 'sid': request.sid})

@socketio.on('disconnect')
def handle_disconnect():
    """클라이언트 연결 해제"""
    print(f"🔌 클라이언트 연결 해제: {request.sid}")
    
    # 해당 소켓의 플레이어 찾기 및 정리
    for player_id, player in game_state.players.items():
        if player.socket_id == request.sid:
            player.status = 'offline'
            if player.current_room:
                game_state.leave_room(player_id, player.current_room)
            break

@socketio.on('join_game')
def handle_join_game(data):
    """게임 참여"""
    try:
        player_data = data.get('player', {})
        platform_data = data.get('platform', 'web')
        player_id = player_data.get('id') or f"player_{uuid.uuid4().hex[:8]}"
        
        # 기존 플레이어 업데이트 또는 새 플레이어 생성
        existing_player = game_state.get_player(player_id)
        if existing_player:
            existing_player.socket_id = request.sid
            existing_player.status = 'online'
            existing_player.platform = platform_data
            existing_player.last_active = time.time()
            player = existing_player
        else:
            player = Player(
                id=player_id,
                name=player_data.get('name', f'Player_{random.randint(1000, 9999)}'),
                points=player_data.get('points', 1000),
                job=player_data.get('job', 'warrior'),
                platform=platform_data,
                socket_id=request.sid
            )
            game_state.add_player(player)
        
        # 플레이어를 로비 룸에 추가
        join_room('lobby')
        
        emit('join_success', {
            'player': asdict(player),
            'lobby_data': game_state.get_lobby_data()
        })
        
        # 다른 플레이어들에게 알림
        emit('player_joined', {
            'player': {
                'id': player.id,
                'name': player.name,
                'level': player.level,
                'wins': player.wins,
                'status': player.status,
                'platform': player.platform
            }
        }, room='lobby', include_self=False)
        
    except Exception as e:
        print(f"게임 참여 오류: {e}")
        emit('error', {'message': '게임 참여에 실패했습니다.'})

@socketio.on('create_room')
def handle_create_room(data):
    """방 생성"""
    try:
        room_name = data.get('room_name', '').strip()
        player_id = data.get('player_id')
        
        if not room_name or not player_id:
            emit('error', {'message': '방 이름과 플레이어 ID가 필요합니다.'})
            return
        
        if player_id not in game_state.players:
            emit('error', {'message': '플레이어를 찾을 수 없습니다.'})
            return
        
        room_id = game_state.create_room(room_name, player_id)
        if room_id:
            join_room(room_id)
            leave_room('lobby')
            
            emit('room_created', {
                'room_id': room_id,
                'room_name': room_name
            })
            
            # 로비에 방 정보 업데이트
            emit('lobby_update', game_state.get_lobby_data(), room='lobby')
        else:
            emit('error', {'message': '방 생성에 실패했습니다.'})
            
    except Exception as e:
        print(f"방 생성 오류: {e}")
        emit('error', {'message': '방 생성 중 오류가 발생했습니다.'})

@socketio.on('join_room')
def handle_join_room(data):
    """방 입장"""
    try:
        room_id = data.get('room_id')
        player_id = data.get('player_id')
        
        if not room_id or not player_id:
            emit('error', {'message': '방 ID와 플레이어 ID가 필요합니다.'})
            return
        
        if room_id not in game_state.rooms:
            emit('error', {'message': '방을 찾을 수 없습니다.'})
            return
        
        if game_state.join_room(player_id, room_id):
            join_room(room_id)
            leave_room('lobby')
            
            room = game_state.rooms[room_id]
            emit('room_joined', {
                'room_id': room_id,
                'room_name': room.name,
                'players': [asdict(game_state.players[pid]) for pid in room.players if pid in game_state.players]
            })
            
            # 방의 다른 플레이어들에게 알림
            player = game_state.players[player_id]
            emit('player_joined_room', {
                'player': asdict(player)
            }, room=room_id, include_self=False)
            
            # 전투 시작 확인
            if room.status == 'in_battle':
                emit('battle_started', {
                    'room_id': room_id,
                    'players': room.players,
                    'current_turn': room.current_turn,
                    'battle_data': room.battle_data
                }, room=room_id)
            
            # 로비 업데이트
            emit('lobby_update', game_state.get_lobby_data(), room='lobby')
        else:
            emit('error', {'message': '방 입장에 실패했습니다.'})
            
    except Exception as e:
        print(f"방 입장 오류: {e}")
        emit('error', {'message': '방 입장 중 오류가 발생했습니다.'})

@socketio.on('leave_room')
def handle_leave_room(data):
    """방 나가기"""
    try:
        room_id = data.get('room_id')
        player_id = data.get('player_id')
        
        if room_id and player_id:
            game_state.leave_room(player_id, room_id)
            leave_room(room_id)
            join_room('lobby')
            
            emit('room_left', {'room_id': room_id})
            emit('lobby_update', game_state.get_lobby_data(), room='lobby')
            
            # 방의 다른 플레이어들에게 알림
            emit('player_left_room', {
                'player_id': player_id
            }, room=room_id)
            
    except Exception as e:
        print(f"방 나가기 오류: {e}")

@socketio.on('use_skill')
def handle_use_skill(data):
    """스킬 사용"""
    try:
        skill_id = data.get('skill_id')
        player_id = data.get('player_id')
        room_id = data.get('room_id')
        
        if not all([skill_id, player_id, room_id]):
            emit('error', {'message': '필수 데이터가 누락되었습니다.'})
            return
        
        if room_id not in game_state.rooms:
            emit('error', {'message': '방을 찾을 수 없습니다.'})
            return
        
        room = game_state.rooms[room_id]
        if room.status != 'in_battle':
            emit('error', {'message': '전투 중이 아닙니다.'})
            return
        
        if room.current_turn != player_id:
            emit('error', {'message': '당신의 턴이 아닙니다.'})
            return
        
        if skill_id not in WEAPON_SKILLS:
            emit('error', {'message': '존재하지 않는 스킬입니다.'})
            return
        
        skill = WEAPON_SKILLS[skill_id]
        pattern = BULLET_PATTERNS.get(skill['pattern'], BULLET_PATTERNS['vertical_line'])
        
        # 탄막 생성
        bullets = []
        for i in range(pattern['bullets']):
            bullet = Bullet(
                id=f"bullet_{uuid.uuid4().hex[:8]}",
                x=400,  # 중앙 시작
                y=300,
                target_x=400 + random.randint(-200, 200),
                target_y=100 if player_id == room.players[0] else 500,
                speed=pattern['speed'],
                damage=skill['damage'],
                bullet_type=pattern['type'],
                pattern=skill['pattern'],
                owner=player_id
            )
            bullets.append(asdict(bullet))
            
            # 전투 데이터에 탄막 추가
            room.battle_data['bullets'][bullet.id] = asdict(bullet)
        
        # 스킬 사용 알림
        emit('skill_used', {
            'skill_id': skill_id,
            'skill': skill,
            'pattern': pattern,
            'bullets': bullets,
            'caster': player_id
        }, room=room_id)
        
        # 턴 변경 (3초 후)
        def switch_turn():
            time.sleep(3)
            if room_id in game_state.rooms and game_state.rooms[room_id].status == 'in_battle':
                current_players = game_state.rooms[room_id].players
                current_turn_index = current_players.index(room.current_turn)
                next_turn_index = (current_turn_index + 1) % len(current_players)
                game_state.rooms[room_id].current_turn = current_players[next_turn_index]
                game_state.rooms[room_id].battle_data['turn_start_time'] = time.time()
                
                socketio.emit('turn_changed', {
                    'current_turn': game_state.rooms[room_id].current_turn,
                    'turn_start_time': time.time()
                }, room=room_id)
        
        turn_thread = threading.Thread(target=switch_turn, daemon=True)
        turn_thread.start()
        
    except Exception as e:
        print(f"스킬 사용 오류: {e}")
        emit('error', {'message': '스킬 사용 중 오류가 발생했습니다.'})

@socketio.on('player_move')
def handle_player_move(data):
    """플레이어 이동"""
    try:
        player_id = data.get('player_id')
        room_id = data.get('room_id')
        x = data.get('x')
        y = data.get('y')
        
        if room_id in game_state.rooms and room_id in game_state.active_battles:
            battle_data = game_state.active_battles[room_id]
            if player_id in battle_data['player_positions']:
                battle_data['player_positions'][player_id] = {'x': x, 'y': y}
                
                # 다른 플레이어들에게 위치 업데이트
                emit('player_moved', {
                    'player_id': player_id,
                    'x': x,
                    'y': y
                }, room=room_id, include_self=False)
                
    except Exception as e:
        print(f"플레이어 이동 오류: {e}")

@socketio.on('bullet_hit')
def handle_bullet_hit(data):
    """탄막 충돌"""
    try:
        bullet_id = data.get('bullet_id')
        target_player_id = data.get('target_player_id')
        room_id = data.get('room_id')
        damage = data.get('damage', 20)
        
        if room_id not in game_state.rooms:
            return
        
        room = game_state.rooms[room_id]
        if room.status != 'in_battle':
            return
        
        # 플레이어 데미지 처리
        if target_player_id in game_state.players:
            player = game_state.players[target_player_id]
            player.hp = max(0, player.hp - damage)
            
            # 전투 데이터 업데이트
            if room_id in game_state.active_battles:
                game_state.active_battles[room_id]['player_hp'][target_player_id] = player.hp
            
            # 데미지 알림
            emit('player_damaged', {
                'player_id': target_player_id,
                'damage': damage,
                'current_hp': player.hp
            }, room=room_id)
            
            # 체력이 0이 되면 전투 종료
            if player.hp <= 0:
                # 승자 결정
                winner_id = None
                for pid in room.players:
                    if pid != target_player_id:
                        winner_id = pid
                        break
                
                if winner_id:
                    game_state.end_battle(room_id, winner_id)
                    emit('battle_ended', {
                        'winner_id': winner_id,
                        'loser_id': target_player_id
                    }, room=room_id)
        
        # 탄막 제거
        if (room_id in game_state.active_battles and 
            bullet_id in game_state.active_battles[room_id]['bullets']):
            del game_state.active_battles[room_id]['bullets'][bullet_id]
            
    except Exception as e:
        print(f"탄막 충돌 처리 오류: {e}")

@socketio.on('join_matchmaking')
def handle_join_matchmaking(data):
    """매칭 대기열 참가"""
    try:
        player_id = data.get('player_id')
        mode = data.get('mode', 'casual')  # casual, ranked, custom
        platform = data.get('platform', 'web')  # web, mobile, desktop
        
        if not player_id or player_id not in game_state.players:
            emit('error', {'message': '플레이어를 찾을 수 없습니다.'})
            return
        
        player = game_state.players[player_id]
        if player.status == 'in_battle':
            emit('error', {'message': '전투 중에는 매칭할 수 없습니다.'})
            return
        
        if player.current_room:
            emit('error', {'message': '방에서 나간 후 매칭해주세요.'})
            return
        
        if game_state.join_matchmaking(player_id, mode, platform):
            player.status = 'matchmaking'
            emit('matchmaking_joined', {
                'mode': mode,
                'queue_status': game_state.get_matchmaking_status(),
                'estimated_wait': '30-60초'
            })
            
            # 다른 플레이어들에게 상태 업데이트
            emit('lobby_update', game_state.get_lobby_data(), room='lobby')
        else:
            emit('error', {'message': '이미 매칭 대기열에 있습니다.'})
    
    except Exception as e:
        print(f"매칭 참가 오류: {e}")
        emit('error', {'message': '매칭 참가 중 오류가 발생했습니다.'})

@socketio.on('leave_matchmaking')
def handle_leave_matchmaking(data):
    """매칭 대기열 나가기"""
    try:
        player_id = data.get('player_id')
        
        if player_id and game_state.leave_matchmaking(player_id):
            if player_id in game_state.players:
                game_state.players[player_id].status = 'online'
            
            emit('matchmaking_left', {
                'queue_status': game_state.get_matchmaking_status()
            })
            
            # 로비 업데이트
            emit('lobby_update', game_state.get_lobby_data(), room='lobby')
    
    except Exception as e:
        print(f"매칭 나가기 오류: {e}")

@socketio.on('send_match_request')
def handle_send_match_request(data):
    """대결신청 보내기"""
    try:
        from_player_id = data.get('from_player_id')
        to_player_id = data.get('to_player_id') 
        message = data.get('message', '')
        
        if not from_player_id or not to_player_id:
            emit('error', {'message': '필수 정보가 누락되었습니다.'})
            return
        
        if from_player_id not in game_state.players or to_player_id not in game_state.players:
            emit('error', {'message': '플레이어를 찾을 수 없습니다.'})
            return
        
        from_player = game_state.players[from_player_id]
        to_player = game_state.players[to_player_id]
        
        if to_player.status == 'in_battle':
            emit('error', {'message': '상대방이 전투 중입니다.'})
            return
        
        if to_player.status == 'offline':
            emit('error', {'message': '상대방이 오프라인 상태입니다.'})
            return
        
        request_id = game_state.send_match_request(from_player_id, to_player_id, message)
        
        if request_id:
            emit('match_request_sent', {
                'request_id': request_id,
                'to_player': {
                    'id': to_player.id,
                    'name': to_player.name
                }
            })
            
            # 상대방에게 대결신청 알림
            if to_player.socket_id:
                emit('match_request_received', {
                    'request_id': request_id,
                    'from_player': {
                        'id': from_player.id,
                        'name': from_player.name,
                        'level': from_player.level,
                        'wins': from_player.wins
                    },
                    'message': message or f"{from_player.name}님이 대결을 신청했습니다!"
                }, room=to_player.socket_id)
        else:
            emit('error', {'message': '대결신청을 보낼 수 없습니다. (이미 신청했거나 조건 불일치)'})
    
    except Exception as e:
        print(f"대결신청 오류: {e}")
        emit('error', {'message': '대결신청 중 오류가 발생했습니다.'})

@socketio.on('respond_match_request')
def handle_respond_match_request(data):
    """대결신청 응답"""
    try:
        request_id = data.get('request_id')
        accepted = data.get('accepted', False)
        
        if not request_id:
            emit('error', {'message': '요청 ID가 필요합니다.'})
            return
        
        if request_id not in game_state.match_requests:
            emit('error', {'message': '존재하지 않는 요청입니다.'})
            return
        
        request = game_state.match_requests[request_id]
        from_player = game_state.get_player(request.from_player_id)
        to_player = game_state.get_player(request.to_player_id)
        
        if not from_player or not to_player:
            emit('error', {'message': '플레이어를 찾을 수 없습니다.'})
            return
        
        if game_state.respond_match_request(request_id, accepted):
            if accepted:
                emit('match_request_accepted', {
                    'request_id': request_id,
                    'opponent': {
                        'id': from_player.id,
                        'name': from_player.name
                    }
                })
                
                # 신청자에게 수락 알림
                if from_player.socket_id:
                    emit('match_request_response', {
                        'request_id': request_id,
                        'accepted': True,
                        'opponent_name': to_player.name
                    }, room=from_player.socket_id)
            else:
                emit('match_request_declined', {
                    'request_id': request_id
                })
                
                # 신청자에게 거절 알림
                if from_player.socket_id:
                    emit('match_request_response', {
                        'request_id': request_id,
                        'accepted': False,
                        'opponent_name': to_player.name
                    }, room=from_player.socket_id)
            
            # 요청 정리
            if request_id in game_state.match_requests:
                del game_state.match_requests[request_id]
        else:
            emit('error', {'message': '요청 응답에 실패했습니다.'})
    
    except Exception as e:
        print(f"대결신청 응답 오류: {e}")
        emit('error', {'message': '대결신청 응답 중 오류가 발생했습니다.'})

@socketio.on('get_match_requests')
def handle_get_match_requests(data):
    """대결신청 목록 조회"""
    try:
        player_id = data.get('player_id')
        
        if player_id:
            requests = game_state.get_match_requests_for_player(player_id)
            emit('match_requests_list', {'requests': requests})
    
    except Exception as e:
        print(f"대결신청 목록 오류: {e}")

@socketio.on('get_matchmaking_status')
def handle_get_matchmaking_status():
    """매칭 시스템 상태 조회"""
    try:
        status = game_state.get_matchmaking_status()
        emit('matchmaking_status', status)
    except Exception as e:
        print(f"매칭 상태 조회 오류: {e}")

@socketio.on('admin_action')
def handle_admin_action(data):
    """관리자 액션"""
    try:
        action = data.get('action')
        player_id = data.get('player_id')
        admin_password = data.get('password', '')
        
        # 간단한 관리자 인증 (실제로는 더 안전한 방법 사용)
        if admin_password != 'admin123':
            emit('error', {'message': '관리자 권한이 없습니다.'})
            return
        
        if action == 'kick_player':
            target_id = data.get('target_id')
            if target_id in game_state.players:
                player = game_state.players[target_id]
                if player.socket_id:
                    socketio.emit('kicked', {'message': '관리자에 의해 추방되었습니다.'}, 
                                 room=player.socket_id)
                game_state.remove_player(target_id)
                emit('admin_action_success', {'action': 'kick', 'target_id': target_id})
                emit('lobby_update', game_state.get_lobby_data(), room='lobby')
        
        elif action == 'adjust_points':
            target_id = data.get('target_id')
            new_points = data.get('new_points', 0)
            if target_id in game_state.players:
                game_state.players[target_id].points = new_points
                emit('admin_action_success', {
                    'action': 'adjust_points', 
                    'target_id': target_id,
                    'new_points': new_points
                })
        
        elif action == 'broadcast':
            message = data.get('message', '')
            emit('admin_broadcast', {'message': message}, broadcast=True)
            emit('admin_action_success', {'action': 'broadcast'})
        
        elif action == 'reset_all':
            game_state.players.clear()
            game_state.rooms.clear()
            game_state.active_battles.clear()
            game_state._create_dummy_data()
            emit('admin_action_success', {'action': 'reset_all'})
            emit('lobby_update', game_state.get_lobby_data(), room='lobby')
            
    except Exception as e:
        print(f"관리자 액션 오류: {e}")
        emit('error', {'message': '관리자 액션 처리 중 오류가 발생했습니다.'})

@socketio.on('get_lobby_data')
def handle_get_lobby_data():
    """로비 데이터 요청"""
    emit('lobby_data', game_state.get_lobby_data())

# ===== 서버 시작 =====

if __name__ == '__main__':
    print("🎮 사이버 배틀 아레나 v4.0 Python 서버 시작")
    print("🌐 서버 주소: http://localhost:5000")
    print("⚔️ 실시간 멀티플레이어 탄막 전투 게임")
    print("🎯 Socket.IO를 통한 실시간 통신")
    print("-" * 50)
    
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
