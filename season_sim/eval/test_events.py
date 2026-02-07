import unittest

from season_sim.common.events import (
    MINI_SEASON_EVENTS,
    MINI_SEASON_SLUGS,
    canonical_event_name,
    canonical_event_slug,
)


class TestEventMapping(unittest.TestCase):
    def test_roundtrip_slug_name(self):
        for name in MINI_SEASON_EVENTS:
            slug = canonical_event_slug(name)
            self.assertEqual(canonical_event_name(slug), name)

    def test_roundtrip_name_slug(self):
        for slug in MINI_SEASON_SLUGS:
            name = canonical_event_name(slug)
            self.assertEqual(canonical_event_slug(name), slug)


if __name__ == "__main__":
    unittest.main()
