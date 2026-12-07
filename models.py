from dataclasses import dataclass
import heapq
import numpy as np


@dataclass
class Cow:
    """Описание одной коровы в модели стада."""
    cow_id: int
    stage: str              # "fresh" (новотельная), "lactating" (дойная), "dry" (сухостойная)
    days_in_stage: int
    lactation_num: int = 1
    health_score: float = 1.0
    inseminations: int = 0
    is_pregnant: bool = False
    fresh_period_days: int = 30

    def daily_yield(self, yield_lactating: float, yield_fresh: float) -> float:
        """Считает суточный удой коровы в литрах."""
        if self.stage == "dry":
            return 0.0

        base = yield_fresh if self.stage == "fresh" else yield_lactating
        if self.lactation_num == 1:
            parity_factor = 0.92
        elif self.lactation_num > 4:
            parity_factor = 0.95
        else:
            parity_factor = 1.0

        return round(base * parity_factor * self.health_score, 3)

    def milking_priority_weight(self, yield_lactating: float, yield_fresh: float) -> float:
        """Считает приоритет коровы при постановке в очередь на доение."""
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
        Переводит корову на следующий день.
        Если корова выбыла из стада, возвращает True.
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
    """Модель доильного зала и расчёт его загрузки."""
    capacity_cows_per_hour: float
    sessions_per_day: int
    working_hours_per_day: float
    session_duration_hours: float = 6.0

    @property
    def max_milkings_per_day(self) -> float:
        """Максимальное количество доений за одни сутки."""
        return self.capacity_cows_per_hour * self.working_hours_per_day

    def schedule_queue(self, cows: list, yield_lactating: float, yield_fresh: float) -> list:
        """Формирует очередь коров на доение по убыванию приоритета."""
        heap = []
        for cow in cows:
            if cow.stage != "dry":
                weight = cow.milking_priority_weight(yield_lactating, yield_fresh)
                heapq.heappush(heap, (-weight, cow.cow_id, cow.stage))

        stage_names = {
            "fresh": "Новотельная",
            "lactating": "Основная дойная",
            "dry": "Сухостойная",
        }

        ordered = []
        while heap:
            neg_w, cid, stg = heapq.heappop(heap)
            ordered.append((round(-neg_w, 2), cid, stage_names.get(stg, stg)))
        return ordered

    def evaluate_daily_load(self, milking_cows_count: int) -> dict:
        """Считает процент загрузки доильного зала за сутки."""
        required_milkings = milking_cows_count * self.sessions_per_day
        max_milkings = self.max_milkings_per_day

        if max_milkings > 0:
            utilization_pct = (required_milkings / max_milkings) * 100.0
        else:
            utilization_pct = 0.0

        overloaded = required_milkings > max_milkings

        if required_milkings > 0:
            milkable_ratio = min(1.0, max_milkings / required_milkings)
        else:
            milkable_ratio = 1.0

        return {
            "required_milkings": required_milkings,
            "max_milkings": max_milkings,
            "utilization_pct": utilization_pct,
            "overloaded": overloaded,
            "milkable_ratio": milkable_ratio,
        }