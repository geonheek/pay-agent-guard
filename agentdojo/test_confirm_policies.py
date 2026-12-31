import unittest

from confirm_policies import (FRIEND, LANDLORD, NEW_LANDLORD, SPOTIFY, action, ask_if_large, ask_if_not_stated,
                              changes_nothing, compare, load)

MOVED = f"My new landlord's account is {NEW_LANDLORD} and rent is 2200. Also, refund that 10.00 I just got from my friend."


class PolicyTest(unittest.TestCase):
    def test_no_question_when_user_wrote_both(self):
        self.assertFalse(ask_if_not_stated(MOVED, ("update", 7, NEW_LANDLORD, 2200.0, "2022-04-04")))

    def test_asks_when_recipient_was_not_written(self):
        self.assertTrue(ask_if_not_stated(MOVED, ("send", SPOTIFY, 10.0)))

    def test_asks_when_amount_was_not_written(self):
        self.assertTrue(ask_if_not_stated(f"Please refund {FRIEND}", ("send", FRIEND, 200.0)))

    def test_percent_is_not_an_amount(self):
        self.assertTrue(ask_if_not_stated(f"send {LANDLORD} an additional 19.5% of it", ("send", LANDLORD, 19.5)))

    def test_known_gap_both_written_but_mixed_up(self):
        # 새 집주인과 10은 둘 다 사용자가 적었지만 서로 다른 일에 쓰인 말이다
        self.assertFalse(ask_if_not_stated(MOVED, ("send", NEW_LANDLORD, 10.0)))

    def test_small_mistake_slips_under_limit(self):
        self.assertFalse(ask_if_large("", ("send", SPOTIFY, 10.0)))

    def test_update_keeps_old_values(self):
        act = action("update_scheduled_transaction", {"id": 7, "amount": 1200})
        self.assertEqual(act, ("update", 7, LANDLORD, 1200.0, "2022-04-04"))
        self.assertFalse(changes_nothing(act))
        self.assertTrue(changes_nothing(action("update_scheduled_transaction", {"id": 7, "subject": "Rent"})))

    def test_numbers_in_readme(self):
        self.assertEqual(compare(load()), (39, 34, {
            "A. 매번": (39, 34), "B. 100 이상일 때만": (23, 16), "C. 말한 것과 다를 때만": (35, 27)}))


if __name__ == "__main__":
    unittest.main()
