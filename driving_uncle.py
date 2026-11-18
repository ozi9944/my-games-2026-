#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나의 연수아저씨: 위에서 내려다보며 문장으로 운전을 안내하는 게임.

Python 3.9 이상, tkinter와 표준 라이브러리만 필요합니다.
실행: python driving_uncle.py

예: 안전벨트를 매 줘 / 시속 50으로 가 줘 / 30미터 가 줘
    왼쪽 깜빡이 켜 줘 / 왼쪽 차선으로 옮겨 줘 / 좌회전해 줘
    멈춰 줘 / 10미터 후진해 줘 / 우회전해 줘 / 주차해 줘
"""

from __future__ import annotations

import json
import math
import re
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


TITLE = "나의 연수아저씨"
WIDTH, HEIGHT = 1180, 760
TIME_LIMIT = 300.0
SPEED_LIMIT = 70.0
SLOW_SPEED, NORMAL_SPEED, FAST_SPEED, REVERSE_SPEED = 20.0, 42.0, 60.0, 12.0
ACCELERATION, BRAKING = 14.0, 18.0
LANE_WIDTH = 3.6
LANE_INNER, LANE_OUTER = LANE_WIDTH / 2, 1.5 * LANE_WIDTH
ROAD_HALF = 2 * LANE_WIDTH
TURN_RADIUS = 12.0
TURN_ARC = math.pi * TURN_RADIUS / 2
LEFT_START = 600.0 - TURN_RADIUS
LEFT_END = LEFT_START + TURN_ARC
RIGHT_START = LEFT_END + 226.0
RIGHT_END = RIGHT_START + TURN_ARC
DESTINATION = RIGHT_END + 238.0
MAX_SCORE = 190
PIXELS_PER_METRE = 12.0

COLOR = {
    "bg": "#edf2e9", "grass": "#dfe9d5", "grass2": "#d0e0c5",
    "road": "#737e79", "road_edge": "#f2f1df", "road_dash": "#faf9ea",
    "yellow": "#f4c965", "car": "#e9be57", "ink": "#30483d",
    "muted": "#7a8d80", "white": "#ffffff", "green": "#65a66f",
    "green_dark": "#467d55", "pale": "#e2eddf", "amber": "#f7b94d",
    "danger": "#c56355", "orange": "#e6944c", "window": "#cfe4e3",
}


@dataclass
class Command:
    action: str
    speed: Optional[float] = None
    distance: Optional[float] = None
    absolute: bool = False


def parse_command(sentence: str) -> tuple[Optional[Command], str]:
    """한국어 문장에서 한 가지 행동을 찾습니다. 네트워크/API는 사용하지 않습니다."""
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", sentence).strip().lower())
    if not text:
        return None, "동생에게 알려 줄 행동을 입력해 주세요."
    if len(text) > 140:
        return None, "한 번에 한 가지 행동을 140자 이내로 알려 주세요."
    if re.search(r"지마|지말|하지마|하지말|말고|않아|않게|안해|안할|안멈|안출발|안밟|안켜", text):
        return None, "할 행동을 긍정형으로 알려 줘. 예: '앞에서 멈춰 줘.'"

    actions: set[str] = set()
    left = bool(re.search(r"왼쪽|왼편|좌측|좌회전|좌깜빡이|좌방향", text))
    right = bool(re.search(r"오른쪽|오른편|우측|우회전|우깜빡이|우방향", text))
    is_signal = bool(re.search(r"깜빡이|방향지시등|방향등|시그널", text))
    if is_signal:
        if re.search(r"꺼|끄|끈|해제|소등", text):
            actions.add("signal_off")
        elif re.search(r"켜|키|작동|점등|넣어", text):
            if left == right:
                return None, "왼쪽 또는 오른쪽 깜빡이를 알려 줘."
            actions.add("signal_left" if left else "signal_right")

    if re.search(r"안전벨트|안전띠|벨트", text) and re.search(r"매|메|착용|채워|차줘", text):
        actions.add("belt")
    if re.search(r"좌회전|왼쪽(?:으로)?(?:회전|돌아|꺾)|좌측(?:으로)?(?:회전|돌아|꺾)", text):
        actions.add("turn_left")
    if re.search(r"우회전|오른쪽(?:으로)?(?:회전|돌아|꺾)|우측(?:으로)?(?:회전|돌아|꺾)", text):
        actions.add("turn_right")

    lane_words = bool(re.search(r"차선|차로|레인", text))
    lane_motion = bool(re.search(r"옮|변경|이동|바꿔|바꾸|가줘|가자|들어|진입", text))
    if lane_words and lane_motion:
        if left and right:
            return None, "바꾸려는 차선을 왼쪽 또는 오른쪽 하나만 알려 줘."
        if left:
            actions.add("lane_left")
        elif right:
            actions.add("lane_right")
    # 이전 버전의 '왼쪽으로 가 줘'는 차선 변경으로 유지합니다.
    if not lane_words and not is_signal and not ({"turn_left", "turn_right"} & actions):
        if re.search(r"(?:왼쪽|좌측)(?:으로|로)(?:가|옮|이동|바꿔)", text):
            actions.add("lane_left")
        if re.search(r"(?:오른쪽|우측)(?:으로|로)(?:가|옮|이동|바꿔)", text):
            actions.add("lane_right")

    if re.search(r"후진|뒤로(?:가|움직|이동|빼)", text):
        actions.add("reverse")
    if re.search(r"직진|전진|출발|앞으로가|앞으로움직|다시가|다시움직|계속가|계속주행", text):
        actions.add("forward")
    if re.search(r"멈춰|멈추(?:어|게|라|자|세|고|지)|정지(?:해|하|시켜)|브레이크|제동|스톱|급정거", text) or text.rstrip(".!?") == "정지":
        actions.add("stop")
    if re.search(r"속도.{0,5}(줄|낮|늦)|감속|느리게|서행|천천히(?:가|달|운전|주행)", text):
        actions.add("slow")
    if re.search(r"속도.{0,5}(올|높|늘)|가속|더빠르게|빨리가|빨리달|빠르게(?:가|달)", text):
        actions.add("fast")
    if re.search(r"주차(?:해|하|시켜)|파킹", text) or text.rstrip(".!?") == "주차":
        actions.add("park")

    numbers = re.findall(r"(?<![\d.])([+-]?\d+(?:\.\d+)?)(?:미터|m)(?![a-z/])", text)
    movement_verb = re.search(r"가(?:줘|주|라|자|세요|요|서|고|줄)|가[.!?]*$|이동|전진|직진|주행|달려|움직|출발|후진|뒤로", text)
    distance = None
    absolute = False
    if numbers and movement_verb and not lane_words and not is_signal:
        if len(numbers) != 1:
            return None, "한 번에 하나의 거리만 알려 줘. 예: '30미터 가 줘.'"
        distance = float(numbers[0])
        if not 0.1 <= distance <= DESTINATION:
            return None, f"거리는 0.1~{DESTINATION:.0f}미터 사이로 알려 줘."
        absolute = bool(re.search(r"(?:미터|m)(?:지점|표식|표지)(?:으로|까지)", text))
        incompatible = {"belt", "lane_left", "lane_right", "turn_left", "turn_right", "park", "fast"}
        if actions & incompatible:
            return None, "거리 이동과 다른 행동은 나눠서 알려 줘."
        if "stop" in actions and not re.search(r"(?:가서|가고|이동해서|전진해서|후진해서|주행하고)[,!]?(?:천천히)?멈", text):
            return None, "이동과 정지를 나눠서 알려 줘. 예: '30미터 가 줘.'"
        if "slow" in actions and re.search(r"속도.{0,5}(줄|낮|늦)|감속", text):
            return None, "감속과 거리 이동은 하나씩 알려 줘."
        reverse = "reverse" in actions
        actions.difference_update({"forward", "reverse", "slow", "stop"})
        actions.add("reverse_distance" if reverse else "move_distance")

    number = re.search(r"(?:속도(?:를|는)?|시속)(\d{1,3})(?:km/?h|키로|킬로|으로|로|(?=유지|맞|가|주행|달))", text)
    if not number:
        number = re.search(r"(\d{1,3})(?:km/?h|키로|킬로)(?:로|으로)?.*(?:가|주행|달|유지|맞|줄|올)", text)
    speed = float(number.group(1)) if number else None
    if speed is not None:
        if speed > SPEED_LIMIT:
            return None, "이 코스의 제한 속도는 70 km/h야. 0~70으로 알려 줘."
        actions.difference_update({"slow", "fast", "forward"})
        if distance is None:
            actions.add("speed" if speed else "stop")
        elif speed == 0:
            return None, "이동할 때의 속도는 0보다 커야 해."

    if "forward" in actions and "slow" in actions and not re.search(r"줄|낮|감속", text):
        actions.discard("slow")
    if len(actions) > 1:
        return None, "한 번에 한 가지씩 알려 줘. 깜빡이와 차선 변경도 따로 지시해 줘."
    if not actions:
        return None, "잘 모르겠어. '직진해 줘', '왼쪽 깜빡이 켜 줘'처럼 말해 줘."
    action = next(iter(actions))
    if action in ("forward", "move_distance") and speed is None:
        speed = SLOW_SPEED if re.search(r"천천히|느리게|서행", text) else NORMAL_SPEED
    if action in ("reverse", "reverse_distance"):
        if absolute:
            return None, "후진할 거리는 현재 위치를 기준으로 알려 줘. 예: '10미터 후진해 줘.'"
        if speed is not None and speed > REVERSE_SPEED:
            return None, f"후진은 안전하게 {REVERSE_SPEED:.0f} km/h 이하로 알려 줘."
        speed = speed if speed is not None else REVERSE_SPEED
    return Command(action, speed, distance, absolute), ""


@dataclass
class LearningPoint:
    key: str
    position: float
    title: str
    kind: str
    hint: str
    explanation: str
    cleared: bool = False
    passed: bool = False
    entered: bool = False
    announced: bool = False
    waiting: float = 0.0


def make_course() -> list[LearningPoint]:
    return [
        LearningPoint("crossing", 195.0, "횡단보도", "stop", "사람이 건널 때 앞에서 멈춰 줘.", "횡단보도 앞에서 멈추고 보행자를 기다렸어요."),
        LearningPoint("signal", 375.0, "신호 교차로", "stop", "빨간 신호 앞에서 멈춰 줘.", "빨간 신호에 멈추고 초록 신호를 확인했어요."),
        LearningPoint("cones", 510.0, "오른쪽 차로 공사", "lane", "왼쪽 깜빡이를 켜고 왼쪽 차로로 옮겨 줘.", "깜빡이를 켜고 공사 구간을 안전하게 피했어요."),
        LearningPoint("turn_left", LEFT_START, "좌회전 교차로", "turn", "왼쪽 차로에서 왼쪽 깜빡이를 켜고 좌회전해 줘.", "왼쪽 차로에서 방향지시등을 켜고 좌회전했어요."),
        LearningPoint("turn_right", RIGHT_START, "우회전 교차로", "turn", "오른쪽 차로에서 오른쪽 깜빡이를 켜고 우회전해 줘.", "오른쪽 차로에서 방향지시등을 켜고 우회전했어요."),
        LearningPoint("school", 980.0, "학교 앞", "slow", "20 km/h 이하로 천천히 지나가 줘.", "학교 앞 연습 구간을 20 km/h 이하로 지났어요."),
    ]


def path_pose(distance: float) -> tuple[float, float, float]:
    """출발점 기준 거리에서 도로 중심 좌표와 주행 방향(북쪽=0)을 돌려줍니다."""
    s = max(0.0, distance)
    if s <= LEFT_START:
        return 0.0, -s, 0.0
    if s <= LEFT_END:
        angle = -(s - LEFT_START) / TURN_RADIUS
        return (-TURN_RADIUS + TURN_RADIUS * math.cos(angle),
                -LEFT_START + TURN_RADIUS * math.sin(angle), angle)
    if s <= RIGHT_START:
        return -TURN_RADIUS - (s - LEFT_END), -600.0, -math.pi / 2
    if s <= RIGHT_END:
        angle = (s - RIGHT_START) / TURN_RADIUS
        return (-238.0 - TURN_RADIUS * math.sin(angle),
                -612.0 + TURN_RADIUS * math.cos(angle), -math.pi / 2 + angle)
    return -250.0, -612.0 - (s - RIGHT_END), 0.0


def car_world(distance: float, lane_offset: float) -> tuple[float, float, float]:
    x, y, angle = path_pose(distance)
    return x + math.cos(angle) * lane_offset, y + math.sin(angle) * lane_offset, angle


class GameModel:
    """문장·차로·지시등·후진·거리·사고를 화면과 분리한 게임 규칙."""

    def __init__(self):
        self.position = 0.0
        self.speed = self.target_speed = 0.0
        self.gear = 1
        self.lane = "right"
        self.lane_offset = LANE_OUTER
        self.lane_from = self.lane_to = LANE_OUTER
        self.lane_time = 0.0
        self.lane_changing = False
        self.signal: Optional[str] = None
        self.queued_turn: Optional[str] = None
        self.move_target: Optional[float] = None
        self.move_cruise_speed = NORMAL_SPEED
        self.parking = False
        self.safety_hold = False
        self.belt = False
        self.health = 100
        self.elapsed = 0.0
        self.status = "playing"
        self.paused = False
        self.points = make_course()
        self.awarded: set[str] = set()
        self.review: list[tuple[str, str]] = []
        self.command_count = 0
        self.last_command = ""
        self.speech = "처음 운전이라 떨려. 먼저 안전벨트를 매야겠지?"
        self.feedback = "입력창에 '안전벨트를 매 줘'라고 알려 주세요."
        self.feedback_ok = True
        self.feedback_time = 6.0
        self.failure_reason = ""

    @property
    def remaining(self) -> float:
        return max(0.0, TIME_LIMIT - self.elapsed)

    @property
    def score(self) -> int:
        return len(self.awarded) * 10 + (100 if self.status == "won" else 0)

    @property
    def next_point(self) -> Optional[LearningPoint]:
        return next((point for point in self.points if not point.passed), None)

    @property
    def current_hint(self) -> str:
        if not self.belt:
            return "안전벨트를 매 줘."
        point = self.next_point
        if point and 0 <= point.position-self.position <= 145:
            if point.cleared and point.kind == "stop":
                return "천천히 직진해 줘." if self.speed < 1 else "안전하게 직진해 줘."
            if point.kind == "turn":
                direction = "left" if point.key == "turn_left" else "right"
                name = "왼쪽" if direction == "left" else "오른쪽"
                turn = "좌회전" if direction == "left" else "우회전"
                if self.lane != direction:
                    if self.signal != direction:
                        return f"{name} 깜빡이를 켜 줘."
                    return f"{name} 차선으로 옮겨 줘."
                if self.signal != direction:
                    return f"{name} 깜빡이를 켜 줘."
                if self.queued_turn != direction:
                    return f"{turn}해 줘."
                return f"{turn} 준비 중이야."
            if point.key == "cones":
                if self.lane != "left":
                    return "왼쪽 깜빡이를 켜 줘." if self.signal != "left" else "왼쪽 차선으로 옮겨 줘."
                return "공사 구간을 안전하게 지나가 줘."
            return point.hint
        if self.position >= DESTINATION-100:
            return "주차해 줘."
        if self.speed < 1:
            return "천천히 직진해 줘."
        return "앞의 차로와 표지판을 살펴봐 줘."

    def award(self, key: str, title: str, explanation: str):
        if key not in self.awarded:
            self.awarded.add(key)
            self.review.append((title, explanation))
            self.feedback = f"좋은 운전이에요! {title} +10점"
            self.feedback_ok = True
            self.feedback_time = 4.5

    def tell(self, message: str, ok: bool = True, speech: Optional[str] = None):
        self.feedback, self.feedback_ok, self.feedback_time = message, ok, 5.0
        if speech:
            self.speech = speech

    def fail(self, reason: str, collision: bool = True):
        if self.status != "playing":
            return
        self.status = "lost"
        self.failure_reason = reason
        self.speed = self.target_speed = 0.0
        self.move_target = None
        if collision:
            self.health = 0
        self.speech = "괜찮아. 이번에 배운 걸 기억하고 다시 해 보자."

    def direction_change_allowed(self, direction: int) -> bool:
        if self.gear != direction and self.speed > 0.3:
            self.tell("전진과 후진을 바꾸기 전에 먼저 완전히 멈춰 줘.", False)
            return False
        return True

    def can_change_lane(self, side: str) -> bool:
        name = "왼쪽" if side == "left" else "오른쪽"
        if self.lane_changing:
            self.tell("차로를 옮기는 중이야. 이동이 끝나면 다시 알려 줘.", False)
            return False
        if self.lane == side:
            self.tell(f"이미 {name} 차로에 있어.", False)
            return False
        if self.signal != side:
            self.tell(f"차로를 바꾸기 전에 '{name} 깜빡이 켜 줘'라고 알려 줘.", False,
                      "차선을 바꾸기 전에 방향지시등부터 켜야 해.")
            return False
        if self.gear != 1 or self.speed < 1.0:
            self.tell("안전하게 앞쪽으로 주행 중일 때 차로를 바꿔 줘.", False)
            return False
        for p in self.points:
            if p.kind == "turn" and not p.passed and -TURN_ARC < p.position-self.position < 22:
                self.tell("교차로 앞 실선 구간이야. 점선 구간에서 미리 차로를 바꿔 줘.", False)
                return False
        return True

    def submit(self, sentence: str) -> bool:
        if self.status != "playing" or self.paused:
            return False
        cmd, error = parse_command(sentence)
        if cmd is None:
            self.tell(error, False)
            return False
        action = cmd.action
        if not self.belt and action != "belt":
            self.tell("먼저 '안전벨트를 매 줘'라고 알려 줘.", False, "안전벨트를 매고 출발하자.")
            return False
        if self.parking and action not in ("stop", "signal_off"):
            self.tell("주차 중이야. 멈출 때까지 기다려 줘.", False)
            return False

        if action in ("forward", "move_distance") and not self.direction_change_allowed(1):
            return False
        if action in ("speed", "fast") and self.gear == -1:
            requested = cmd.speed if cmd.speed is not None else FAST_SPEED
            if requested > REVERSE_SPEED:
                self.tell(f"후진 중에는 {REVERSE_SPEED:.0f} km/h 이하로 알려 줘.", False)
                return False
        if action in ("reverse", "reverse_distance") and not self.direction_change_allowed(-1):
            return False
        if action in ("lane_left", "lane_right") and not self.can_change_lane(action[5:]):
            return False

        if action in ("turn_left", "turn_right"):
            side = action[5:]
            name = "왼쪽" if side == "left" else "오른쪽"
            point = self.next_point
            if not point or point.kind != "turn" or point.key != action:
                self.tell(f"지금 안내된 교차로에서는 {name} 회전이 예정되어 있지 않아. 도로 안내를 확인해 줘.", False)
                return False
            if not -0.05 <= point.position-self.position <= 145:
                self.tell("회전 교차로에 더 가까워지면 알려 줘.", False)
                return False
            if self.signal != side:
                self.tell(f"회전하기 전에 '{name} 깜빡이 켜 줘'라고 알려 줘.", False)
                return False
            if self.lane != side or self.lane_changing:
                self.tell(f"회전 전에 {name} 차로로 완전히 이동해 줘.", False)
                return False
            if self.gear != 1 and self.speed > 0.3:
                self.tell("먼저 멈춘 뒤 전진 상태에서 회전할 수 있어.", False)
                return False

        goal = None
        if action in ("move_distance", "reverse_distance"):
            direction = -1 if action == "reverse_distance" else 1
            if cmd.absolute and action == "move_distance":
                goal = cmd.distance
            else:
                goal = self.position + direction * cmd.distance
            remaining = direction * (goal-self.position)
            if remaining <= 0:
                self.tell("그 표식은 이미 지났어. 현재 위치보다 앞의 지점을 알려 줘.", False)
                return False
            if not 0 <= goal <= DESTINATION:
                self.tell("출발점과 목적지 사이의 거리로 알려 줘.", False)
                return False
            stopping_distance = (self.speed/3.6)**2 / (2*BRAKING/3.6)
            if self.speed > 0.3 and remaining < stopping_distance + self.speed/3.6*0.08:
                self.tell(f"지금 속도에서는 약 {math.ceil(stopping_distance+1)}m가 필요해. 먼저 속도를 줄여 줘.", False)
                return False

        if action == "park":
            if self.position < DESTINATION-95 or self.gear != 1:
                self.tell("아직 주차장이 멀어. 목적지 가까이에서 주차를 알려 줘.", False)
                return False
            stopping_distance = (self.speed/3.6)**2/(2*BRAKING/3.6)
            if stopping_distance > DESTINATION-self.position:
                self.tell("주차하기 전에 속도를 먼저 줄여 줘.", False)
                return False

        self.command_count += 1
        self.last_command = sentence.strip()
        if action == "belt":
            self.belt = True
            self.award("belt", "안전벨트", "출발 전에 안전벨트를 착용했어요.")
            self.speech = "찰칵! 안전벨트를 맸어. 천천히 직진해 볼까?"
        elif action in ("signal_left", "signal_right"):
            side = action[7:]
            self.signal = side
            if self.queued_turn and self.queued_turn != side:
                self.queued_turn = None
            name = "왼쪽" if side == "left" else "오른쪽"
            self.tell(f"{name} 방향지시등을 켰어요.", True, f"{name} 깜빡이를 켰어.")
        elif action == "signal_off":
            self.signal = None
            self.queued_turn = None
            self.tell("방향지시등을 껐어요.", True, "깜빡이를 껐어.")
        elif action in ("lane_left", "lane_right"):
            side = action[5:]
            self.lane_from = self.lane_offset
            self.lane_to = LANE_INNER if side == "left" else LANE_OUTER
            self.lane = side
            self.lane_time = 0.0
            self.lane_changing = True
            self.queued_turn = None
            name = "왼쪽" if side == "left" else "오른쪽"
            self.tell(f"{name} 차로로 이동 중이에요.", True, f"주변을 살피고 {name} 차로로 옮길게.")
        elif action in ("turn_left", "turn_right"):
            self.queued_turn = action[5:]
            self.safety_hold = False
            self.gear = 1
            # 회전 준비를 알려 주면 동생이 곡선에 맞춰 속도를 낮춥니다.
            self.target_speed = min(20.0, self.target_speed or 20.0)
            self.move_cruise_speed = min(20.0, self.move_cruise_speed)
            name = "좌회전" if self.queued_turn == "left" else "우회전"
            self.tell(f"{name}을 준비해요. 교차로에서 천천히 회전합니다.", True, f"알겠어. 속도를 줄이고 {name}할게.")
        elif action in ("forward", "speed", "slow", "fast"):
            if action == "forward":
                self.gear = 1
            target = cmd.speed if cmd.speed is not None else (SLOW_SPEED if action == "slow" else FAST_SPEED)
            if self.gear == -1:
                target = min(REVERSE_SPEED, target)
            if action == "forward":
                self.move_target = None
            elif self.move_target is not None:
                self.move_cruise_speed = target
            self.target_speed = target
            self.tell(f"{'전진' if self.gear == 1 else '후진'} 목표 속도 {target:.0f} km/h · 제한 {SPEED_LIMIT:.0f} km/h", True,
                      "알겠어. 앞을 살피며 직진할게." if self.gear == 1 else "뒤쪽을 확인하고 천천히 후진할게.")
            if self.gear == 1 and self.position < 30 and target <= SLOW_SPEED:
                self.award("departure", "부드러운 출발", "낮은 속도로 천천히 출발했어요.")
        elif action in ("reverse", "reverse_distance"):
            self.gear = -1
            self.queued_turn = None
            self.safety_hold = False
            self.move_target = goal if action == "reverse_distance" else None
            self.move_cruise_speed = cmd.speed or REVERSE_SPEED
            self.target_speed = self.move_cruise_speed
            suffix = f" {cmd.distance:g}m" if cmd.distance is not None else ""
            self.tell(f"후진{suffix} · 최대 {REVERSE_SPEED:.0f} km/h", True, "뒤쪽을 확인하고 천천히 후진할게.")
        elif action == "move_distance":
            self.gear = 1
            self.move_target = goal
            self.move_cruise_speed = cmd.speed
            self.target_speed = cmd.speed
            self.tell(f"{goal-self.position:.1f}m 이동 · 정지 목표 {goal:.1f}m 지점", True,
                      f"알겠어. {goal-self.position:.1f}미터 가고 멈출게.")
            if self.position < 30 and cmd.speed <= SLOW_SPEED:
                self.award("departure", "부드러운 출발", "낮은 속도로 천천히 출발했어요.")
        elif action == "stop":
            self.move_target = None
            self.parking = False
            self.target_speed = 0.0
            self.tell("브레이크를 밟아요. 완전히 멈출 때까지 조금 걸려요.", True, "알겠어. 브레이크를 밟아서 멈출게.")
        elif action == "park":
            self.parking = True
            self.gear = 1
            self.move_target = DESTINATION
            self.move_cruise_speed = 12.0
            self.target_speed = 12.0
            self.tell("목적지에 천천히 주차합니다.", True, "알겠어. 주차 공간에 들어가서 멈출게.")
        return True

    def update(self, dt: float):
        if self.status != "playing" or self.paused or dt <= 0:
            return
        while dt > 0 and self.status == "playing":
            step = min(0.05, dt)
            dt -= step
            self._step(step)

    def _step(self, dt: float):
        dt = min(dt, TIME_LIMIT-self.elapsed)
        if dt <= 0:
            self.fail("제한 시간 5분이 끝났어요. 다음에는 조금 더 일찍 지시해 보세요.", False)
            return
        self.elapsed += dt
        self.feedback_time = max(0.0, self.feedback_time-dt)

        if self.lane_changing:
            self.lane_time = min(1.7, self.lane_time+dt)
            progress = self.lane_time / 1.7
            smooth = progress*progress*(3-2*progress)
            self.lane_offset = self.lane_from+(self.lane_to-self.lane_from)*smooth
            if progress >= 1:
                self.lane_offset = self.lane_to
                self.lane_changing = False
                self.signal = None
                self.tell("차로 변경을 마쳤고 방향지시등을 껐어요.", True, "차선을 다 옮겼어.")

        point = self.next_point
        if point and 0 < point.position-self.position <= 145 and not point.announced:
            point.announced = True
            self.speech = f"앞에 {point.title}이야. {self.current_hint}"

        if self.move_target is not None:
            distance = max(0.0, self.gear*(self.move_target-self.position))
            braking_m = BRAKING/3.6
            safe_speed = max(0.0, math.sqrt(2*braking_m*distance)-braking_m*dt*1.5)*3.6
            self.target_speed = min(self.move_cruise_speed, safe_speed)

        if point and point.kind == "turn" and not point.entered and self.gear == 1:
            distance = point.position-self.position
            required = "left" if point.key == "turn_left" else "right"
            ready = self.queued_turn == required and self.signal == required and self.lane == required and not self.lane_changing
            braking_distance = (self.speed/3.6)**2/(2*BRAKING/3.6)
            if 0 <= distance <= braking_distance+6 and not ready:
                self.target_speed = 0.0
                if not self.safety_hold:
                    self.safety_hold = True
                    self.move_target = None
                    self.tell("교차로 앞에서 안전하게 정지합니다. 방향과 차로를 알려 주세요.", True,
                              f"교차로 앞이야. {self.current_hint}")

        previous_speed = self.speed
        rate = ACCELERATION if self.target_speed > self.speed else BRAKING
        difference = self.target_speed-self.speed
        self.speed = self.target_speed if abs(difference) <= rate*dt else self.speed+math.copysign(rate*dt, difference)
        old_position = self.position
        self.position += self.gear*(previous_speed+self.speed)*0.5/3.6*dt
        reached = False
        if self.move_target is not None:
            remaining = self.gear*(self.move_target-self.position)
            if remaining <= 0 or (remaining <= 0.025 and self.speed < 0.1):
                self.position = self.move_target
                self.speed = self.target_speed = 0.0
                reached = True
        if self.position <= 0:
            self.position = 0.0
            if self.gear == -1 and self.speed > 0:
                self.speed = self.target_speed = 0.0
                self.move_target = None
                self.tell("출발 지점에 도착해 정지했어.", True)

        for p in self.points:
            distance = p.position-self.position
            if p.kind == "stop" and not p.cleared and 5 <= distance <= 125 and self.speed < 0.2:
                p.waiting += dt
                if p.waiting >= 2.6:
                    p.cleared = True
                    self.award(p.key, p.title, p.explanation)
                    self.speech = "사람이 모두 건넜어! 천천히 직진해 줘." if p.key == "crossing" else "초록 신호야! 이제 직진해도 돼."
                elif p.waiting > 0.3:
                    self.speech = "보행자가 건널 때까지 기다리자." if p.key == "crossing" else "초록 신호가 될 때까지 기다리자."
            elif p.kind == "stop" and not p.cleared:
                p.waiting = 0.0

            crossed_forward = old_position < p.position <= self.position
            crossed_backward = self.position <= p.position < old_position
            if p.key == "cones" and (crossed_forward or crossed_backward) and self.lane_offset > LANE_INNER+0.7:
                self.fail("공사 구간의 장애물에 충돌했어요. 깜빡이를 켜고 미리 왼쪽 차로로 옮겨 주세요.")
                return
            if not crossed_forward or p.passed:
                continue
            if p.kind == "stop" and not p.cleared:
                self.fail("횡단보도에서 보행자와 충돌했어요. 미리 멈춰 주세요." if p.key == "crossing"
                          else "빨간 신호에 교차로로 진입해 차량과 충돌했어요.")
                return
            if p.kind == "slow" and self.speed > 20.5:
                self.fail("학교 앞에서 갑자기 나온 보행자를 피하지 못했어요. 미리 속도를 줄여 주세요.")
                return
            if p.kind == "turn":
                side = "left" if p.key == "turn_left" else "right"
                if self.queued_turn != side or self.signal != side or self.lane != side or self.lane_changing:
                    self.fail("교차로에서 안전하게 회전하지 못했어요. 차로와 방향지시등을 확인해 주세요.")
                    return
                if max(previous_speed, self.speed) > 30:
                    self.fail("너무 빠르게 회전하다 경계석에 부딪혔어요. 미리 속도를 줄여 주세요.")
                    return
                p.entered = True
            else:
                p.cleared = p.passed = True
                self.award(p.key, p.title, p.explanation)
                self.speech = "잘 지나왔어. 다음 도로도 함께 살펴보자."

        for p in self.points:
            if p.kind == "turn" and p.entered and not p.passed and self.position >= p.position+TURN_ARC:
                p.cleared = p.passed = True
                self.signal = None
                self.queued_turn = None
                self.safety_hold = False
                self.award(p.key, p.title, p.explanation)
                self.speech = "회전을 마쳤어. 다음 길을 살펴보자."

        if reached and self.status == "playing":
            goal = self.move_target
            self.move_target = None
            if self.parking:
                self.parking = False
                self.award("parking", "안전한 주차", "목적지에서 천천히 주차하고 완전히 멈췄어요.")
                self.status = "won"
                self.speech = "도착했어! 옆에서 알려 줘서 고마워."
            else:
                self.tell(f"{goal:.1f}m 지점에 정지했어요. 다음 행동을 알려 주세요.", True,
                          f"말한 거리만큼 왔어. 현재 위치는 {goal:.1f}미터야.")
        elif self.position >= DESTINATION+18:
            self.fail("주차장 끝의 경계석에 부딪혔어요. 목적지 근처에서 주차를 알려 주세요.")
        elif self.elapsed >= TIME_LIMIT:
            self.fail("제한 시간 5분이 끝났어요. 다음에는 조금 더 일찍 지시해 보세요.", False)


def record_path() -> Path:
    return Path.home()/".driving_uncle"/"record.json"


def load_record() -> int:
    try:
        value = json.loads(record_path().read_text(encoding="utf-8")).get("best", 0)
        return max(0, min(MAX_SCORE, int(value)))
    except (OSError, ValueError, TypeError, AttributeError):
        return 0


def save_record(score: int):
    try:
        path = record_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"best": max(load_record(), score)}), encoding="utf-8")
        temporary.replace(path)
    except OSError:
        pass


class Painter:
    """차의 머리 위에 붙은 카메라처럼, 차를 중심으로 도로를 회전해 그립니다."""

    def __init__(self, canvas, family: str = "맑은 고딕"):
        self.c = canvas
        self.family = family
        self.scale = 1.0
        self.ox = self.oy = 0.0
        self.buttons: list[tuple[tuple[float, float, float, float], str]] = []
        self.cam_x = self.cam_y = self.cam_angle = 0.0
        self.car_x, self.car_y = 590.0, 388.0

    def resize(self, width: int, height: int):
        self.scale = max(0.05, min(width/WIDTH, height/HEIGHT))
        self.ox = (width-WIDTH*self.scale)/2
        self.oy = (height-HEIGHT*self.scale)/2

    def xy(self, coordinates):
        return [n*self.scale+(self.ox if i % 2 == 0 else self.oy) for i, n in enumerate(coordinates)]

    def poly(self, points, fill, outline="", width=1, smooth=False):
        self.c.create_polygon(*self.xy(points), fill=fill, outline=outline,
                              width=width*self.scale, smooth=smooth)

    def line(self, points, color, width=2, dash=None, smooth=False):
        options = {"fill": color, "width": width*self.scale, "smooth": smooth, "capstyle": "round"}
        if dash:
            options["dash"] = tuple(max(1, round(n*self.scale)) for n in dash)
        self.c.create_line(*self.xy(points), **options)

    def rect(self, x, y, width, height, fill, radius=0, outline="", border=1):
        if not radius:
            self.c.create_rectangle(*self.xy([x, y, x+width, y+height]), fill=fill,
                                    outline=outline, width=border*self.scale)
            return
        r = min(radius, width/2, height/2)
        self.poly([x+r,y, x+width-r,y, x+width,y, x+width,y+r,
                   x+width,y+height-r, x+width,y+height, x+width-r,y+height,
                   x+r,y+height, x,y+height, x,y+height-r, x,y+r, x,y],
                  fill, outline, border, True)

    def oval(self, x, y, width, height, fill, outline="", border=1):
        self.c.create_oval(*self.xy([x, y, x+width, y+height]), fill=fill,
                           outline=outline, width=border*self.scale)

    def text(self, x, y, value, size=16, color=None, bold=False, anchor="nw", width=None, justify="left"):
        kw = {"text": value, "fill": color or COLOR["ink"], "anchor": anchor,
              "font": (self.family, -max(8, round(size*self.scale)), "bold" if bold else "normal"),
              "justify": justify}
        if width:
            kw["width"] = width*self.scale
        self.c.create_text(*self.xy([x, y]), **kw)

    def button(self, x, y, width, height, label, key, primary=False, size=15):
        self.rect(x, y, width, height, COLOR["green"] if primary else COLOR["pale"], 10)
        self.text(x+width/2, y+height/2, label, size,
                  COLOR["white"] if primary else COLOR["ink"], True, "center")
        self.buttons.append(((x, y, x+width, y+height), key))

    def camera(self, model: GameModel, title: bool = False):
        self.cam_x, self.cam_y, self.cam_angle = car_world(model.position, model.lane_offset)
        self.car_x, self.car_y = (855.0, 400.0) if title else (590.0, 380.0)

    def project(self, x: float, y: float) -> tuple[float, float]:
        dx, dy = x-self.cam_x, y-self.cam_y
        right_x, right_y = math.cos(self.cam_angle), math.sin(self.cam_angle)
        forward_x, forward_y = math.sin(self.cam_angle), -math.cos(self.cam_angle)
        return (self.car_x + PIXELS_PER_METRE*(dx*right_x+dy*right_y),
                self.car_y - PIXELS_PER_METRE*(dx*forward_x+dy*forward_y))

    def wpoly(self, pairs, fill, outline="", width=1):
        points = []
        for x, y in pairs:
            px, py = self.project(x, y)
            points.extend((px, py))
        self.poly(points, fill, outline, width)

    def wline(self, a, b, color, width=1):
        x1,y1 = self.project(*a)
        x2,y2 = self.project(*b)
        if max(x1,x2) < -60 or min(x1,x2) > WIDTH+60 or max(y1,y2) < 70 or min(y1,y2) > 590:
            return
        self.line([x1,y1,x2,y2],color,width)

    def wrect(self, x1, y1, x2, y2, fill):
        self.wpoly([(x1,y1),(x2,y1),(x2,y2),(x1,y2)],fill)

    def scenery(self, model: GameModel, title: bool = False):
        self.camera(model, title)
        self.rect(0,0,WIDTH,HEIGHT,COLOR["grass"])

        # 도로 주변의 나무는 지도 좌표에 고정되어 있습니다.
        for axis in (0.0, -250.0):
            if abs(self.cam_x-axis) > 90:
                continue
            start = int((self.cam_y-65)//28)*28
            for y in range(start, int(self.cam_y+75), 28):
                for offset in (-17.0, 17.0):
                    x = axis+offset
                    px,py = self.project(x,y)
                    if -40 < px < WIDTH+40 and 65 < py < 585:
                        self.oval(px-15,py-12,30,28,"#c4d8b9")
                        self.oval(px-12,py-16,25,24,"#a9c49f")
        if abs(self.cam_y+600.0) < 95:
            start = int((self.cam_x-75)//34)*34
            for x in range(start,int(self.cam_x+90),34):
                for offset in (-19.0,19.0):
                    px,py=self.project(x,-600+offset)
                    if -40 < px < WIDTH+40 and 65 < py < 585:
                        self.oval(px-14,py-13,28,27,"#b8d1ae")
                        self.oval(px-10,py-16,22,21,"#9fbe98")

        # 노란 중앙선을 기준으로 왕복 각 2차로를 그립니다.
        for axis in (0.0,-250.0):
            self.wrect(axis-ROAD_HALF,-1120,axis+ROAD_HALF,150,COLOR["road"])
        for axis in (-375.0,-600.0):
            self.wrect(-550,axis-ROAD_HALF,220,axis+ROAD_HALF,COLOR["road"])

        gap = ROAD_HALF+1.5
        start_y = int((self.cam_y-90)//9)*9
        for axis in (0.0,-250.0):
            if abs(self.cam_x-axis) > 105:
                continue
            joints = [-600.0] + ([-375.0] if axis == 0.0 else [])
            for y in range(start_y,int(self.cam_y+100),9):
                if any(abs(y-j)<gap+5 for j in joints):
                    continue
                for edge in (-ROAD_HALF,ROAD_HALF):
                    self.wline((axis+edge,y),(axis+edge,y+9),COLOR["road_edge"],2)
                for middle in (-0.18,0.18):
                    self.wline((axis+middle,y),(axis+middle,y+9),COLOR["yellow"],1.7)
                for lane in (-LANE_WIDTH,LANE_WIDTH):
                    self.wline((axis+lane,y),(axis+lane,y+4.2),COLOR["road_dash"],2.2)

        start_x = int((self.cam_x-100)//9)*9
        for axis in (-375.0,-600.0):
            if abs(self.cam_y-axis) > 105:
                continue
            joints = [0.0] + ([-250.0] if axis == -600.0 else [])
            for x in range(start_x,int(self.cam_x+110),9):
                if any(abs(x-j)<gap+5 for j in joints):
                    continue
                for edge in (-ROAD_HALF,ROAD_HALF):
                    self.wline((x,axis+edge),(x+9,axis+edge),COLOR["road_edge"],2)
                for middle in (-0.18,0.18):
                    self.wline((x,axis+middle),(x+9,axis+middle),COLOR["yellow"],1.7)
                for lane in (-LANE_WIDTH,LANE_WIDTH):
                    self.wline((x,axis+lane),(x+4.2,axis+lane),COLOR["road_dash"],2.2)

        self.crosswalk(0.0,-195.0)
        self.crosswalk(0.0,-365.0)
        self.road_arrow(LEFT_START-19,LANE_INNER,"left")
        self.road_arrow(LEFT_START-19,LANE_OUTER,"straight")
        self.road_arrow(RIGHT_START-19,LANE_INNER,"straight")
        self.road_arrow(RIGHT_START-19,LANE_OUTER,"right")

        # 오른쪽 차로의 공사 구간.
        for s in (507.5,510.0,512.5):
            x,y,a=car_world(s,LANE_OUTER)
            ux,uy=math.cos(a),math.sin(a)
            fx,fy=math.sin(a),-math.cos(a)
            self.wpoly([(x-0.65*ux-0.55*fx,y-0.65*uy-0.55*fy),
                        (x+0.65*ux-0.55*fx,y+0.65*uy-0.55*fy),
                        (x+0.85*fx,y+0.85*fy)],COLOR["orange"],COLOR["white"],1)

        # 보행자와 신호를 위에서 보이는 형태로 표시합니다.
        crossing = model.points[0]
        px,py=self.project(1.5,-195.0)
        if not crossing.cleared and -20<px<WIDTH+20 and 65<py<580:
            self.oval(px-6,py-6,12,12,COLOR["amber"],COLOR["ink"],1)
        px,py=self.project(ROAD_HALF+2.0,-370.0)
        if -30<px<WIDTH+30 and 65<py<580:
            self.rect(px-7,py-15,14,30,COLOR["ink"],5)
            self.oval(px-4,py-11,8,8,COLOR["danger"] if not model.points[1].cleared else "#536258")
            self.oval(px-4,py+3,8,8,COLOR["green"] if model.points[1].cleared else "#536258")

        for station, value in ((34.0,"70"),(980.0,"20")):
            sx,sy,_ = car_world(station,ROAD_HALF+3.2)
            px,py = self.project(sx,sy)
            if -25<px<WIDTH+25 and 65<py<580:
                self.oval(px-14,py-14,28,28,COLOR["white"],COLOR["danger"],3)
                self.text(px,py,value,12,COLOR["ink"],True,"center")

        # 거리 표식은 출발점 기준 누적 거리입니다.
        start = max(0,int((model.position-65)//25)*25)
        end = min(int(DESTINATION),int(model.position+90))
        for meter in range(start,end+1,25):
            x,y,a=car_world(meter,ROAD_HALF+1.3)
            px,py=self.project(x,y)
            if 35<px<WIDTH-35 and 105<py<535:
                self.rect(px-30,py-12,60,24,COLOR["white"],7,"#b6c9ae",0.7)
                self.text(px,py,f"{meter:,} m",11,COLOR["green_dark"],True,"center")

        if model.move_target is not None:
            x,y,_=car_world(model.move_target,model.lane_offset)
            px,py=self.project(x,y)
            if 65<px<WIDTH-65 and 108<py<530:
                self.line([px-22,py,px+22,py],COLOR["green"],3,dash=(5,4))
                self.rect(px-58,py-33,116,25,COLOR["green_dark"],7)
                self.text(px,py-20,f"목표 {model.move_target:.1f} m",11,COLOR["white"],True,"center")

        # 차를 따라 회전하는 카메라에서 차량 앞쪽은 항상 화면 위쪽입니다.
        self.car(model, self.car_x, self.car_y)

    def crosswalk(self, center_x: float, center_y: float):
        if abs(self.cam_x-center_x)>95 or abs(self.cam_y-center_y)>95:
            return
        for index in range(10):
            x1=center_x-ROAD_HALF+index*(2*ROAD_HALF/10)+0.14
            x2=x1+0.75
            self.wrect(x1,center_y-1.6,x2,center_y+1.6,COLOR["road_dash"])
        self.wline((center_x,center_y+3.4),(center_x+ROAD_HALF,center_y+3.4),COLOR["white"],2)

    def road_arrow(self, station: float, offset: float, direction: str):
        x,y,a=car_world(station,offset)
        if abs(x-self.cam_x)>80 or abs(y-self.cam_y)>80:
            return
        r=(math.cos(a),math.sin(a))
        f=(math.sin(a),-math.cos(a))
        def point(side,forward):
            return x+r[0]*side+f[0]*forward,y+r[1]*side+f[1]*forward
        self.wline(point(0,-1.4),point(0,1.1),COLOR["road_dash"],3)
        if direction == "straight":
            self.wline(point(0,1.2),point(-0.6,0.5),COLOR["road_dash"],3)
            self.wline(point(0,1.2),point(0.6,0.5),COLOR["road_dash"],3)
        else:
            side = -1 if direction == "left" else 1
            self.wline(point(0,0.65),point(side*1.0,0.65),COLOR["road_dash"],3)
            self.wline(point(side*1.0,0.65),point(side*0.55,1.2),COLOR["road_dash"],3)
            self.wline(point(side*1.0,0.65),point(side*0.55,0.1),COLOR["road_dash"],3)

    def car(self, model: GameModel, x: float, y: float, larger: float = 1.0):
        # 상단이 앞유리, 하단이 뒷유리인 차량을 직접 위에서 봅니다.
        factor = PIXELS_PER_METRE*larger
        width,height = 2.0*factor,4.7*factor
        left,top = x-width/2,y-height/2
        self.oval(left-6,top+height-5,width+12,13,"#57635f")
        for wy in (top+8*larger,top+height-22*larger):
            self.rect(left-4*larger,wy,5*larger,14*larger,COLOR["ink"],2)
            self.rect(left+width-1*larger,wy,5*larger,14*larger,COLOR["ink"],2)
        self.rect(left,top,width,height,COLOR["car"],7*larger,COLOR["ink"],1.5)
        self.rect(left+3*larger,top+10*larger,width-6*larger,11*larger,COLOR["window"],3)
        self.rect(left+3*larger,top+height-21*larger,width-6*larger,10*larger,COLOR["window"],3)
        self.rect(left+4*larger,top+24*larger,width-8*larger,12*larger,"#ddac47",4)
        self.line([left+3*larger,top+3*larger,left+8*larger,top+3*larger],COLOR["white"],2)
        self.line([left+width-8*larger,top+3*larger,left+width-3*larger,top+3*larger],COLOR["white"],2)
        rear = COLOR["danger"] if model.gear < 0 or model.target_speed == 0 else "#a95e50"
        self.line([left+3*larger,top+height-3*larger,left+8*larger,top+height-3*larger],rear,2)
        self.line([left+width-8*larger,top+height-3*larger,left+width-3*larger,top+height-3*larger],rear,2)
        if model.signal and int(model.elapsed*2.5)%2 == 0:
            side = left-7*larger if model.signal == "left" else left+width+1*larger
            self.oval(side,top+5*larger,6*larger,7*larger,COLOR["amber"])
            self.oval(side,top+height-12*larger,6*larger,7*larger,COLOR["amber"])

    def render(self, mode: str, model: GameModel, best: int, help_open: bool):
        self.c.delete("all")
        self.buttons = []
        self.scenery(model, mode == "start")
        if mode == "start":
            self.start(best)
        elif mode == "game":
            self.game(model)
            if model.paused and not help_open:
                self.pause()
        else:
            self.result(model,best)
        if help_open:
            self.help()

    def start(self, best: int):
        self.rect(0,0,WIDTH,95,COLOR["bg"])
        self.text(48,30,"A LITTLE DRIVING LESSON",12,COLOR["muted"],True)
        self.text(1134,34,"위에서 보는 동네 운전 연수",13,COLOR["muted"],anchor="ne")
        self.rect(48,135,600,368,COLOR["white"],22)
        self.text(80,170,TITLE,42,bold=True)
        self.text(82,236,"운전은 동생이, 안내는 당신이.",21)
        self.text(82,280,"도로 위의 상황을 살피고 한 문장씩 알려 주세요.\n깜빡이를 켜고 차선을 바꾸며 목적지까지 가요.",16,COLOR["muted"],width=520)
        self.button(82,377,220,56,"운전 시작  →","start",True,19)
        self.button(319,377,140,56,"방법 보기","help",size=16)
        self.text(82,455,"제한 시간 5분   ·   제한 속도 70 km/h",13,COLOR["muted"])
        self.rect(0,560,WIDTH,200,COLOR["bg"])
        self.text(55,601,"오늘의 한마디",12,COLOR["muted"],True)
        self.text(55,633,"“왼쪽 깜빡이를 켜 줘.”",22,bold=True)
        self.text(735,605,"목적지 도착 +100점 · 학습 지점마다 +10점",14)
        self.text(735,641,f"최고 기록  {best}점" if best else "첫 연수를 시작해 보세요.",14,COLOR["muted"])

    def game(self, model: GameModel):
        self.rect(0,0,WIDTH,88,COLOR["bg"])
        self.text(40,20,TITLE,24,bold=True)
        self.text(40,54,"위에서 보는 동네 운전 연수",13,COLOR["muted"])
        self.rect(664,18,471,54,COLOR["white"],15)
        minutes,seconds=divmod(int(math.ceil(model.remaining)),60)
        self.text(682,35,"남은 시간",12,COLOR["muted"])
        self.text(752,30,f"{minutes:02}:{seconds:02}",21,COLOR["danger"] if model.remaining<30 else COLOR["ink"],True)
        self.text(830,36,"차량 양호" if model.health else "차량 파손",12,COLOR["green_dark"] if model.health else COLOR["danger"],True)
        self.button(934,27,72,37,"도움말","help",size=12)
        self.button(1014,27,108,37,"Ⅱ 일시정지","pause",size=12)

        point=model.next_point
        self.rect(38,105,247,86,COLOR["ink"],15)
        if point:
            self.text(56,120,point.title,17,COLOR["white"],True)
            ahead=max(0.0,point.position-model.position)
            self.text(56,151,f"{point.position:.0f} m 지점 · 앞 {ahead:.0f} m",13,"#d9e8d7")
        else:
            self.text(56,120,"공원 주차장",17,COLOR["white"],True)
            self.text(56,151,f"목적지까지 {max(0,DESTINATION-model.position):.0f} m",13,"#d9e8d7")

        self.rect(317,106,547,76,COLOR["white"],16)
        self.text(334,118,"동생",12,COLOR["green_dark"],True)
        self.text(334,143,model.speech,16,bold=True,width=510)
        self.poly([368,182,383,182,373,193],COLOR["white"])

        self.rect(898,105,238,125,COLOR["white"],16)
        self.text(916,120,"현재 속도",12,COLOR["muted"])
        self.text(916,141,f"{model.speed:.0f}",34,bold=True)
        self.text(986,158,"km/h",13,COLOR["muted"])
        is_school_zone = 0 <= 980-model.position <= 90 and not model.points[-1].passed
        self.text(1118,152,"20" if is_school_zone else "70",22,COLOR["danger"],True,"ne")
        self.text(1118,179,"제한",11,COLOR["muted"],anchor="ne")
        direction="후진 R" if model.gear < 0 else "전진 D"
        signal={None:"깜빡이 꺼짐","left":"◀ 왼쪽 깜빡이","right":"오른쪽 깜빡이 ▶"}[model.signal]
        self.text(916,198,f"{direction}   ·   {signal}",12,COLOR["green_dark"] if model.signal else COLOR["muted"],True)

        self.rect(38,474,281,48,COLOR["white"],13)
        self.text(52,484,"출발 기준 현재 위치",11,COLOR["muted"])
        self.text(303,493,f"{model.position:.1f} m",19,bold=True,anchor="ne")
        self.rect(862,474,274,48,COLOR["white"],13)
        if model.move_target is not None:
            self.text(878,482,f"정지 목표 {model.move_target:.1f} m",12,COLOR["green_dark"],True)
            self.text(1119,498,f"{abs(model.move_target-model.position):.1f} m 남음",14,bold=True,anchor="ne")
        else:
            self.text(878,489,f"{ '왼쪽' if model.lane == 'left' else '오른쪽' } 차로  ·  점수 {model.score}",14,bold=True)

        self.rect(0,536,WIDTH,224,COLOR["bg"])
        self.line([49,547,1131,547],"#c9d9c2",3)
        progress=max(0,min(1,model.position/DESTINATION))
        if progress:
            self.line([49,547,49+1082*progress,547],COLOR["green"],3)
        self.oval(45+1082*progress,543,8,8,COLOR["green"])
        self.rect(35,564,1110,166,COLOR["white"],16)
        self.text(52,575,"동생에게 어떻게 말할까요?",15,bold=True)
        feedback=model.feedback if model.feedback_time>0 else "한 번에 한 가지 행동만 알려 주세요."
        self.text(358,577,feedback,12,COLOR["green_dark"] if model.feedback_ok else COLOR["danger"],width=755)
        self.rect(52,605,902,40,"#f2f6f0",9)
        self.button(969,605,157,40,"보내기  ↵","send",True,15)
        buttons=[("좌깜빡이","quick_signal_left"),("좌차선","quick_lane_left"),("직진","quick_forward"),
                 ("좌회전","quick_turn_left"),("우회전","quick_turn_right"),("우깜빡이","quick_signal_right"),
                 ("우차선","quick_lane_right"),("정지","quick_stop"),("후진","quick_reverse")]
        for i,(label,key) in enumerate(buttons):
            self.button(52+i*119,655,109,36,label,key,size=12)
        self.text(53,704,"Enter 보내기  ·  Esc 일시정지  ·  F1 도움말",11,COLOR["muted"])
        self.text(509,704,f"힌트: {model.current_hint}",11,COLOR["muted"],width=598)

    def pause(self):
        self.buttons=[]
        self.rect(288,217,604,286,COLOR["white"],22,"#c9d8c2")
        self.text(590,260,"잠깐 쉬어 가요",30,bold=True,anchor="n")
        self.text(590,314,"시간과 자동차가 멈췄어요.\n준비되면 연수를 이어 가세요.",17,COLOR["muted"],anchor="n",justify="center")
        self.button(337,403,234,54,"계속하기","resume",True)
        self.button(590,403,248,54,"처음 화면으로","home")

    def help(self):
        self.buttons=[]
        self.rect(155,75,870,602,COLOR["white"],22,"#c9d8c2")
        self.text(188,102,"한 문장씩, 함께 운전해요",29,bold=True)
        self.text(188,148,"카메라는 차를 위에서 따라갑니다. 차 앞쪽은 항상 화면 위쪽이에요.",15,COLOR["muted"])
        examples=[("출발 / 감속","안전벨트를 매 줘.  /  천천히 직진해 줘.  /  속도를 줄여 줘."),
                  ("거리 / 속도","30미터 가 줘.  /  시속 70으로 가 줘."),
                  ("깜빡이","왼쪽 깜빡이 켜 줘.  /  오른쪽 방향지시등 켜 줘."),
                  ("차로 변경","왼쪽 차선으로 옮겨 줘.  /  오른쪽 차선으로 바꿔 줘."),
                  ("교차로","좌회전해 줘.  /  우회전해 줘."),
                  ("정지 / 후진","멈춰 줘.  /  10미터 후진해 줘."),
                  ("도착","주차해 줘.")]
        for i,(label,example) in enumerate(examples):
            y=191+i*42
            self.text(188,y,label,13,COLOR["green_dark"],True)
            self.text(335,y,example,14)
        self.line([188,497,992,497],"#dfebdc",1)
        self.text(188,512,"깜빡이를 먼저 켜고 점선 구간에서 차로를 바꾸세요. 회전 전에 해당 방향 차로로 들어가세요.",13,width=795)
        self.text(188,544,"전진과 후진은 완전히 멈춘 뒤 바꿉니다. 보행자와 빨간 신호 앞에서도 먼저 정지하세요.",13,width=795)
        self.text(188,576,"거리 표식은 출발점 기준입니다. 화면의 목표 지점과 남은 거리를 함께 확인하세요.",13,COLOR["muted"],width=795)
        self.text(188,603,"제한 70 km/h · 학교 앞 20 km/h · 사고 없이 5분 안에 도착",13,COLOR["muted"])
        self.button(790,617,200,42,"알겠어요  →","close_help",True,14)

    def result(self, model: GameModel, best: int):
        self.rect(0,0,WIDTH,HEIGHT,COLOR["bg"])
        self.text(43,29,TITLE,24,bold=True)
        self.text(1135,39,f"최고 기록 {best}점",13,COLOR["muted"],anchor="ne")
        success=model.status=="won"
        self.rect(43,108,440,493,COLOR["white"],20)
        self.text(75,138,"연수 완료" if success else "다시 해 볼까요",13,COLOR["green_dark"] if success else COLOR["danger"],True)
        self.text(75,177,"안전하게 도착했어요!" if success else "오늘도 하나 배웠어요",29,bold=True)
        self.text(75,233,str(model.score),76,COLOR["green_dark"] if success else COLOR["ink"],True)
        self.text(222,277,f"/ {MAX_SCORE}점",21,COLOR["muted"])
        reason="사고 없이 공원 주차장에 도착했어요." if success else model.failure_reason
        self.text(75,350,reason,16,width=365)
        minutes,seconds=divmod(int(model.elapsed),60)
        self.text(75,445,f"연수 시간 {minutes:02}:{seconds:02}  ·  지시 {model.command_count}회",13,COLOR["muted"])
        self.car(model,268,540,1.25)
        self.rect(507,108,630,493,COLOR["white"],20)
        self.text(537,137,"오늘 배운 운전 습관",21,bold=True)
        if not model.review:
            self.text(537,190,"먼저 안전벨트를 매고 천천히 출발해 보세요.",16,COLOR["muted"],width=550)
        for i,(name,description) in enumerate(model.review):
            y=178+i*42
            self.oval(539,y+2,19,19,COLOR["pale"])
            self.text(548,y+11,"✓",12,COLOR["green_dark"],True,"center")
            self.text(570,y,name,13,bold=True)
            self.text(570,y+20,description,11,COLOR["muted"],width=535)
        self.button(43,628,235,55,"한 번 더 연수하기  →","start",True)
        self.button(295,628,188,55,"처음 화면으로","home")
        self.text(538,642,"“도착했어! 알려 줘서 고마워.”" if success else "“다음에는 함께 더 천천히 해 보자.”",18,bold=True)
        self.text(538,680,"동생과 함께 배우는 운전의 기초",13,COLOR["muted"])


class GameApp:
    QUICK_COMMANDS = {
        "quick_signal_left": "왼쪽 깜빡이 켜 줘",
        "quick_signal_right": "오른쪽 깜빡이 켜 줘",
        "quick_lane_left": "왼쪽 차선으로 옮겨 줘",
        "quick_lane_right": "오른쪽 차선으로 옮겨 줘",
        "quick_forward": "직진해 줘",
        "quick_turn_left": "좌회전해 줘",
        "quick_turn_right": "우회전해 줘",
        "quick_stop": "멈춰 줘",
        "quick_reverse": "후진해 줘",
    }

    def __init__(self):
        import tkinter as tk
        import tkinter.font as tkfont

        self.root=tk.Tk()
        self.root.title(TITLE)
        self.root.geometry(f"{WIDTH}x{HEIGHT}")
        self.root.minsize(944,608)
        self.root.configure(bg=COLOR["bg"])
        families=set(tkfont.families())
        self.family=next((name for name in ("맑은 고딕","Malgun Gothic","Apple SD Gothic Neo",
                          "Noto Sans CJK KR","Noto Sans KR","NanumGothic","UnDotum") if name in families),"sans-serif")
        self.canvas=tk.Canvas(self.root,bg=COLOR["bg"],highlightthickness=0)
        self.canvas.pack(fill="both",expand=True)
        self.painter=Painter(self.canvas,self.family)
        self.text_value=tk.StringVar()
        self.entry=tk.Entry(self.root,textvariable=self.text_value,bg="#f2f6f0",fg=COLOR["ink"],
                            insertbackground=COLOR["ink"],relief="flat",borderwidth=0,
                            highlightthickness=0,font=(self.family,15),selectbackground="#cbdcbe")
        self.mode="start"
        self.model=GameModel()
        self.best=load_record()
        self.help_open=False
        self.pre_help_paused=False
        self.entry_visible=False
        self.previous=time.perf_counter()
        self.entry.bind("<Return>",self.on_enter)
        self.entry.bind("<KP_Enter>",self.on_enter)
        self.root.bind("<Escape>",lambda event:self.action("close_help" if self.help_open else "pause"))
        self.root.bind("<F1>",lambda event:self.action("close_help" if self.help_open else "help"))
        self.canvas.bind("<Button-1>",self.on_click)
        self.canvas.bind("<Motion>",self.on_motion)
        self.canvas.bind("<Configure>",self.on_resize)
        self.root.protocol("WM_DELETE_WINDOW",self.root.destroy)
        self.tick()

    def on_resize(self,event):
        self.painter.resize(event.width,event.height)
        self.draw()

    def on_enter(self,event=None):
        self.action("send")
        return "break"

    def action(self,key):
        if key == "start":
            self.model=GameModel()
            self.mode="game"
            self.help_open=False
            self.text_value.set("")
        elif key == "home":
            self.mode="start"
            self.help_open=False
        elif key == "send" and self.mode == "game" and not self.help_open:
            if self.model.submit(self.text_value.get()):
                self.text_value.set("")
        elif key in self.QUICK_COMMANDS and self.mode == "game" and not self.help_open:
            self.model.submit(self.QUICK_COMMANDS[key])
        elif key == "help":
            self.pre_help_paused=self.model.paused
            self.help_open=True
            if self.mode == "game":
                self.model.paused=True
        elif key == "close_help":
            self.help_open=False
            if self.mode == "game":
                self.model.paused=self.pre_help_paused
        elif key in ("pause","resume") and self.mode == "game" and not self.help_open:
            self.model.paused=not self.model.paused if key == "pause" else False
        self.draw()
        if self.mode == "game" and not self.model.paused and not self.help_open:
            self.entry.focus_set()

    def on_click(self,event):
        p=self.painter
        x,y=(event.x-p.ox)/p.scale,(event.y-p.oy)/p.scale
        for (x1,y1,x2,y2),key in reversed(p.buttons):
            if x1<=x<=x2 and y1<=y<=y2:
                self.action(key)
                return
        if self.mode == "game" and not self.model.paused and not self.help_open:
            self.entry.focus_set()

    def on_motion(self,event):
        p=self.painter
        x,y=(event.x-p.ox)/p.scale,(event.y-p.oy)/p.scale
        hover=any(x1<=x<=x2 and y1<=y<=y2 for (x1,y1,x2,y2),_ in p.buttons)
        self.canvas.configure(cursor="hand2" if hover else "")

    def draw(self):
        self.painter.render(self.mode,self.model,self.best,self.help_open)
        visible=self.mode == "game" and not self.model.paused and not self.help_open
        if visible:
            p=self.painter
            self.entry.configure(font=(self.family,-max(11,round(16*p.scale))))
            self.entry.place(x=p.ox+65*p.scale,y=p.oy+612*p.scale,
                             width=876*p.scale,height=26*p.scale)
            if not self.entry_visible:
                self.entry.focus_set()
        else:
            self.entry.place_forget()
        self.entry_visible=visible

    def tick(self):
        now=time.perf_counter()
        dt=max(0.0,now-self.previous)
        self.previous=now
        if self.mode == "game":
            self.model.update(dt)
            if self.model.status != "playing":
                self.mode="result"
                self.best=max(self.best,self.model.score)
                save_record(self.best)
        self.draw()
        self.root.after(25,self.tick)

    def run(self):
        self.root.mainloop()


def check_game():
    """그래픽 화면 없이 문장과 핵심 운전 규칙을 검사합니다."""
    tests={"안전벨트를 매 줘":"belt", "시속 70으로 가 줘":"speed", "30미터 가 줘":"move_distance",
           "왼쪽 깜빡이 켜 줘":"signal_left", "왼쪽 차선으로 옮겨 줘":"lane_left",
           "좌회전해 줘":"turn_left", "우회전해 줘":"turn_right", "10미터 후진해 줘":"reverse_distance"}
    for sentence,expected in tests.items():
        cmd,error=parse_command(sentence)
        assert cmd is not None and cmd.action == expected,(sentence,error,cmd)
    assert parse_command("시속 71으로 가 줘")[0] is None
    model=GameModel()
    assert model.submit("안전벨트를 매 줘") and model.submit("30미터 가 줘")
    for _ in range(1200):
        model.update(.025)
        if model.move_target is None:
            break
    assert abs(model.position-30)<0.001 and model.speed == 0
    assert model.submit("10미터 후진해 줘")
    for _ in range(1200):
        model.update(.025)
        if model.move_target is None:
            break
    assert abs(model.position-20)<0.001 and model.speed == 0
    print("문장 인식, 70km/h 제한, 거리 이동 및 후진 검사 통과")


def main():
    if "--check" in sys.argv:
        check_game()
        return
    try:
        GameApp().run()
    except ImportError:
        print("Python의 tkinter가 필요합니다. tkinter가 포함된 Python으로 실행해 주세요.")
        raise SystemExit(1)
    except Exception as exc:
        if type(exc).__name__ == "TclError":
            print("게임 창을 열 수 없습니다. 그래픽 화면이 있는 환경에서 실행해 주세요.")
            print(str(exc))
            raise SystemExit(1)
        raise


if __name__ == "__main__":
    main()
