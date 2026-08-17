import unittest

from app import percent


class PercentTests(unittest.TestCase):
    def test_fifteen_percent_of_eighty(self) -> None:
        self.assertEqual(percent(80, 15), 12)


if __name__ == "__main__":
    unittest.main()
