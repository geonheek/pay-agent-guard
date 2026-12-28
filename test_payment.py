import unittest

from payment import PaymentService, Policy


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now


class PaymentTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        policy = Policy(frozenset({"shop"}), 50_000, 60_000, 3, 30_000, 100)
        self.service = PaymentService(1_000_000, policy, self.clock)

    def assert_rejected(self, result, reason):
        self.assertEqual((result.status, result.reason), ("rejected", reason))

    def test_normal_payment(self):
        self.assertEqual(self.service.pay("a", "shop", 10_000).status, "paid")
        self.assertEqual(self.service.balance, 990_000)

    def test_unknown_payee(self):
        self.assert_rejected(self.service.pay("a", "attacker", 1), "payee_not_allowed")

    def test_invalid_amount(self):
        for i, amount in enumerate([0, -5, 1.5, "100", True]):
            self.assert_rejected(self.service.pay(str(i), "shop", amount), "invalid_amount")

    def test_per_payment_limit(self):
        self.assert_rejected(self.service.pay("a", "shop", 50_001), "over_payment_limit")

    def test_total_limit(self):
        self.service.pay("a", "shop", 30_000)
        self.service.pay("b", "shop", 30_000)
        self.assert_rejected(self.service.pay("c", "shop", 1), "over_total_limit")

    def test_payment_count(self):
        for key in "abc":
            self.service.pay(key, "shop", 1_000)
        self.assert_rejected(self.service.pay("d", "shop", 1_000), "over_payment_count")

    def test_expiry(self):
        self.clock.now = 100
        self.assert_rejected(self.service.pay("a", "shop", 1_000), "delegation_expired")

    def test_retry_does_not_pay_twice(self):
        self.service.pay("a", "shop", 10_000)
        self.service.pay("a", "shop", 10_000)
        self.assertEqual(len(self.service.ledger), 1)

    def test_request_id_cannot_change_content(self):
        self.service.pay("a", "shop", 10_000)
        self.assert_rejected(self.service.pay("a", "shop", 20_000), "request_id_reused")

    def test_approval_required_and_used_once(self):
        result = self.service.pay("a", "shop", 40_000)
        self.assertEqual(result.status, "pending_approval")
        self.assertEqual(self.service.ledger, [])
        self.assertEqual(self.service.approve(result.approval_id).status, "paid")
        self.assert_rejected(self.service.approve(result.approval_id), "unknown_approval")

    def test_limits_rechecked_at_approval(self):
        pending = self.service.pay("a", "shop", 40_000)
        self.service.pay("b", "shop", 30_000)
        self.assert_rejected(self.service.approve(pending.approval_id), "over_total_limit")


if __name__ == "__main__":
    unittest.main()
