from __future__ import annotations

import unittest

from psyforge.experiments.objects_study import (
    OBJECTS_STUDY_DEV,
    OBJECTS_STUDY_HOLDOUT,
    validate_study_seeds,
)


class StudySeedTests(unittest.TestCase):
    def test_pf3_calendars(self) -> None:
        validate_study_seeds()
        self.assertEqual(len(OBJECTS_STUDY_DEV), 20)
        self.assertEqual(OBJECTS_STUDY_HOLDOUT, tuple(range(61000, 61020)))
        self.assertEqual(OBJECTS_STUDY_DEV[0], 41000)