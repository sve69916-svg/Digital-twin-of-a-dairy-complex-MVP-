import heapq
import numpy as np


class Cow:
    def __init__(
        self,
        cow_id,
        stage,
        days_in_stage,
        lactation_num=2,
        inseminations=0,
        is_pregnant=False,
        fresh_period_days=30,
    ):
        self.cow_id = cow_id
        self.stage = stage  # fresh, lactating или dry
        self.days_in_stage = days_in_stage
        self.lactation_num = lactation_num
        self.inseminations = inseminations
        self.is_pregnant = is_pregnant
        self.fresh_period_days = fresh_period_days

    def daily_yield(self, yield_lactating, yield_fresh):
        if self.stage == "dry":
            return 0.0
        if self.stage == "fresh":
            return float(yield_fresh)
        return float(yield_lactating)

    def milking_priority_weight(self, yield_lactating, yield_fresh):
        if self.stage == "dry":
            return 0.0
        # Новотельных коров ставим в очередь первыми
        bonus = 15.0 if self.stage == "fresh" else 0.0
        return self.daily_yield(yield_lactating, yield_fresh) + bonus

    def step_day(
        self,
        rng,
        lactation_days,
        dry_period_days,
        conception_rate,
        max_inseminations,
        daily_cull_prob,
    ):
        self.days_in_stage += 1

        # Проверяем случайную выбраковку за день
        if rng.random() < daily_cull_prob:
            return True

        if self.stage == "fresh":
            if self.days_in_stage >= self.fresh_period_days:
                self.stage = "lactating"

        elif self.stage == "lactating":
            # Раз в 21 день пробуем осеменить корову после 60-го дня лактации
            if not self.is_pregnant and self.days_in_stage >= 60 and (self.days_in_stage % 21 == 0):
                self.inseminations += 1
                if rng.random() < conception_rate:
                    self.is_pregnant = True
                elif self.inseminations >= max_inseminations:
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


class MilkingParlor:
    def __init__(
        self,
        capacity_cows_per_hour,
        sessions_per_day,
        working_hours_per_day,
        session_duration_hours=9.0,
    ):
        self.capacity_cows_per_hour = capacity_cows_per_hour
        self.sessions_per_day = sessions_per_day
        self.working_hours_per_day = working_hours_per_day
        self.session_duration_hours = session_duration_hours

    def max_milkings_per_day(self):
        return self.capacity_cows_per_hour * self.working_hours_per_day

    def schedule_queue(self, cows, yield_lactating, yield_fresh):
        heap = []
        for cow in cows:
            if cow.stage != "dry":
                weight = cow.milking_priority_weight(yield_lactating, yield_fresh)
                heapq.heappush(heap, (-weight, cow.cow_id, cow.stage))

        names = {
            "fresh": "Новотельная",
            "lactating": "Основная дойная",
            "dry": "Сухостойная",
        }

        ordered = []
        while heap:
            neg_w, cid, stg = heapq.heappop(heap)
            ordered.append((round(-neg_w, 2), cid, names.get(stg, stg)))
        return ordered

    def evaluate_daily_load(self, milking_cows_count):
        required_milkings = milking_cows_count * self.sessions_per_day
        max_milkings = self.max_milkings_per_day()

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