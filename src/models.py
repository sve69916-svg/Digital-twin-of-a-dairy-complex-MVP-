from dataclasses import dataclass, field
import heapq
from typing import List, Literal, Tuple
import numpy as np

CowStage = Literal["fresh", "lactating", "dry"]


@dataclass
class Cow:
    """Агент-корова в цифровом двойнике стада."""
    cow_id: int
    stage: CowStage
    days_in_stage: int
    lactation_num: int = 1
    health_score: float = 1.0 # 1.0 — здорова, < 1.0 — снижение активности/болезнь
    inseminations: int = 0
    is_pregnant: bool = False
    fresh_period_days: int = 30 # длительность новотельного периода

    def daily_yield(self, yield_lactating: float, yield_fresh: float) -> float:
        """Расчёт суточного удоя (л/сут.) с учётом стадии, номера лактации и здоровья."""
        if self.stage == "dry":
            return 0.0

        base = yield_fresh if self.stage == "fresh" else yield_lactating
        parity_factor = 0.92 if self.lactation_num == 1 else (0.95 if self.lactation_num > 4 else 1.0)
        return round(base * parity_factor * self.health_score, 3)

    def milking_priority_weight(self, yield_lactating: float, yield_fresh: float) -> float:
        """
        Вес приоритета для очереди в накопителе:
        выше приоритет у новотельных, высокопродуктивных и животных с риском по здоровью.
        """
        if self.stage == "dry":
            return 0.0
        stage_bonus = 15.0 if self.stage == "fresh" else 0.0
        health_bonus = (1.0 - self.health_score) * 20.0
        return self.daily_yield(yield_lactating, yield_fresh) + stage_bonus + health_bonus

    def step_day(
        self,
        rng: np.random.Generator,
        lactation_days: int,
        dry_period_days: int,
        conception_rate: float,
        daily_cull_prob: float,
    ) -> bool:
        """
        Продвигает состояние коровы на 1 день.
        Возвращает True, если корова выбыла (выбраковка) и должна быть заменена нетелью.
        """
        self.days_in_stage += 1

        if rng.random() < daily_cull_prob:
            return True

        if self.stage == "fresh":
            if self.days_in_stage >= self.fresh_period_days:
                self.stage = "lactating"
        elif self.stage == "lactating":
            if not self.is_pregnant and self.days_in_stage >= 60 and (self.days_in_stage % 21 == 0):
                self.inseminations += 1
                if rng.random() < conception_rate:
                    self.is_pregnant = True
                elif self.inseminations >= 5:
                    return True

            if self.days_in_stage >= lactation_days:
                self.stage = "dry"
                self.days_in_stage = 0
        elif self.stage == "dry":
            if self.days_in_stage >= dry_period_days:
                self.stage = "fresh"
                self.days_in_stage = 0
                self.lactation_num += 1
                self.is_pregnant = False
                self.inseminations = 0

        return False


@dataclass
class MilkingParlor:
    """Модель доильного зала и расчёт загрузки/очереди."""
    capacity_cows_per_hour: float
    sessions_per_day: int
    working_hours_per_day: float
    session_duration_hours: float = 6.0

    @property
    def max_milkings_per_day(self) -> float:
        """Максимально возможное число доений за сутки."""
        return self.capacity_cows_per_hour * self.working_hours_per_day

    def schedule_queue(
        self,
        cows: List[Cow],
        yield_lactating: float,
        yield_fresh: float,
    ) -> List[Tuple[float, int]]:
        """
        Формирует приоритетную очередь доения через heapq (от высшего веса к низшему).
        Возвращает список кортежей (вес_приоритета, cow_id).
        """
        heap = []
        for cow in cows:
            if cow.stage != "dry":
                w = cow.milking_priority_weight(yield_lactating, yield_fresh)
                heapq.heappush(heap, (-w, cow.cow_id))

        ordered = []
        while heap:
            neg_w, cid = heapq.heappop(heap)
            ordered.append((-neg_w, cid))
        return ordered

    def evaluate_daily_load(self, milking_cows_count: int) -> dict:
        """Оценивает загрузку зала за сутки и проверяет ограничение мощности (FR-004, FR-012)."""
        required_milkings = milking_cows_count * self.sessions_per_day
        max_milkings = self.max_milkings_per_day
        utilization_pct = (required_milkings / max_milkings * 100.0) if max_milkings > 0 else 0.0
        overloaded = required_milkings > max_milkings
        milkable_ratio = min(1.0, max_milkings / required_milkings) if required_milkings > 0 else 1.0

        return {
            "required_milkings": required_milkings,
            "max_milkings": max_milkings,
            "utilization_pct": utilization_pct,
            "overloaded": overloaded,
            "milkable_ratio": milkable_ratio,
        }