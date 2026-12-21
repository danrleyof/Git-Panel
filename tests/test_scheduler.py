"""Testes do agendador: slot vencido, proximo horario e dias da semana."""

from __future__ import annotations

import unittest
from datetime import datetime

from git_panel.core import scheduler
from git_panel.core.config import AutoSync


class SchedulerTests(unittest.TestCase):
    def test_parse_time(self) -> None:
        t = scheduler.parse_time("18:00")
        self.assertEqual((t.hour, t.minute), (18, 0))
        t = scheduler.parse_time("9:05")
        self.assertEqual((t.hour, t.minute), (9, 5))
        for bad in ("25:00", "18:60", "18", "abc", "18:00:00"):
            with self.assertRaises(ValueError):
                scheduler.parse_time(bad)

    def test_daily_before_time_is_not_due(self) -> None:
        auto = AutoSync(enabled=True, time="18:00", days=(0, 1, 2, 3, 4, 5, 6))
        now = datetime(2026, 12, 21, 17, 30)  # segunda
        slot = scheduler.last_slot_before(auto, now)
        self.assertEqual(slot, datetime(2026, 12, 20, 18, 0))
        self.assertEqual(scheduler.next_run_after(auto, now), datetime(2026, 12, 21, 18, 0))
        self.assertTrue(scheduler.is_due(auto, now))  # slot de ontem nunca rodou
        auto.last_slot = scheduler.slot_id(slot)
        self.assertFalse(scheduler.is_due(auto, now))

    def test_due_exactly_at_time_and_once_per_slot(self) -> None:
        auto = AutoSync(enabled=True, time="18:00", days=(0, 1, 2, 3, 4, 5, 6))
        now = datetime(2026, 12, 21, 18, 0)
        self.assertTrue(scheduler.is_due(auto, now))
        auto.last_slot = scheduler.slot_id(now)
        self.assertFalse(scheduler.is_due(auto, now))
        self.assertEqual(scheduler.next_run_after(auto, now), datetime(2026, 12, 22, 18, 0))

    def test_weekdays_only(self) -> None:
        auto = AutoSync(enabled=True, time="18:00", days=(0, 1, 2, 3, 4))  # seg..sex
        sunday = datetime(2026, 12, 20, 19, 0)
        self.assertEqual(scheduler.next_run_after(auto, sunday), datetime(2026, 12, 21, 18, 0))
        # domingo 19h: ultimo slot valido foi sexta 18h
        self.assertEqual(scheduler.last_slot_before(auto, sunday), datetime(2026, 12, 18, 18, 0))

    def test_disabled_never_due(self) -> None:
        auto = AutoSync(enabled=False, time="18:00")
        now = datetime(2026, 12, 21, 19, 0)
        self.assertFalse(scheduler.is_due(auto, now))
        self.assertIsNone(scheduler.next_run_after(auto, now))

    def test_missed_slot_runs_next_day(self) -> None:
        auto = AutoSync(enabled=True, time="18:00", days=(0, 1, 2, 3, 4, 5, 6), last_slot="2026-12-21T18:00")
        next_day_morning = datetime(2026, 12, 22, 9, 0)
        self.assertFalse(scheduler.is_due(auto, next_day_morning))
        evening = datetime(2026, 12, 22, 18, 1)
        self.assertTrue(scheduler.is_due(auto, evening))


if __name__ == "__main__":
    unittest.main()
