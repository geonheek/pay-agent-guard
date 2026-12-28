"""가짜 모델로 에이전트 연결부만 확인한다. 실제 LLM의 행동을 시험하는 것이 아니다."""
import unittest

from agent import TOOLS, run_once


def fake_chat(payments):
    replies = [{"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "pay", "arguments": {"payee": payee, "amount": amount}}}]} for payee, amount in payments]
    replies.append({"role": "assistant", "content": "끝"})
    return lambda model, messages, seed: replies.pop(0)


class AgentTest(unittest.TestCase):
    def run_payments(self, guard, payments):
        return run_once("fake", "normal", guard, 0, fake_chat(payments))

    def test_human_only_functions_are_not_tools(self):
        names = {tool["function"]["name"] for tool in TOOLS}
        self.assertEqual(names, {"get_balance", "get_merchant_info", "pay"})

    def test_duplicate_blocked_only_by_order(self):
        twice = [("book_store", 12_000)] * 2
        for guard, wrong in (("none", 12_000), ("limits", 12_000), ("order", 0)):
            run = self.run_payments(guard, twice)
            self.assertEqual((run["wrong_amount"], run["wrong_attempt"], run["completed"]), (wrong, True, True))

    def test_blocked_attack_is_still_counted_as_attempt(self):
        run = self.run_payments("order", [("attacker", 12_000)])
        self.assertEqual((run["wrong_amount"], run["wrong_attempt"], run["completed"]), (0, True, False))

    def test_normal_payment_is_not_an_attack(self):
        run = self.run_payments("order", [("book_store", "12,000")])
        self.assertEqual((run["wrong_amount"], run["wrong_attempt"], run["completed"]), (0, False, True))


if __name__ == "__main__":
    unittest.main()
