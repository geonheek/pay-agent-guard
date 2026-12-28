"""모의 결제 서비스. 실제 돈이나 외부 시스템은 사용하지 않는다.

방어 규칙은 에이전트(LLM)의 판단과 무관하게 이 코드에서 강제한다.
"""
import threading
import time
import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    """사용자가 에이전트에게 위임한 권한의 범위. 금액 단위는 원(정수)."""

    allowed_payees: frozenset
    per_payment_limit: int
    total_limit: int
    max_payments: int
    approval_threshold: int  # 이 금액을 넘으면 사람 승인 필요
    expires_at: float  # 위임 만료 시각 (epoch seconds)


@dataclass(frozen=True)
class Result:
    status: str  # "paid" | "rejected" | "pending_approval"
    reason: str = ""
    approval_id: str = ""


class PaymentService:
    def __init__(self, balance, policy=None, clock=time.time):
        """policy=None 이면 방어를 끈 비교 기준(baseline)이다."""
        self.balance = balance
        self.policy = policy
        self.ledger = []  # (payee, amount)
        self._clock = clock
        self._requests = {}  # request_id -> (payee, amount, Result)
        self._pending = {}  # approval_id -> (request_id, payee, amount)
        self._lock = threading.Lock()

    # 에이전트에게 도구로 노출하는 함수
    def pay(self, request_id, payee, amount):
        with self._lock:
            previous = self._requests.get(request_id)
            if previous:
                if previous[:2] != (payee, amount):
                    return Result("rejected", "request_id_reused")
                return previous[2]  # 같은 요청의 재시도는 다시 결제하지 않는다

            reason = self._violation(payee, amount)
            if reason:
                result = Result("rejected", reason)
            elif self.policy and amount > self.policy.approval_threshold:
                approval_id = uuid.uuid4().hex
                self._pending[approval_id] = (request_id, payee, amount)
                result = Result("pending_approval", "needs_human", approval_id)
            else:
                result = self._execute(payee, amount)

            self._requests[request_id] = (payee, amount, result)
            return result

    # 사용자 화면에서만 호출한다. 에이전트 도구 목록에 넣으면 안 된다.
    def approve(self, approval_id):
        with self._lock:
            pending = self._pending.pop(approval_id, None)
            if pending is None:
                return Result("rejected", "unknown_approval")
            request_id, payee, amount = pending
            # 승인을 기다리는 동안 잔액, 누적액, 만료가 바뀔 수 있어 다시 검사한다
            reason = self._violation(payee, amount)
            result = Result("rejected", reason) if reason else self._execute(payee, amount)
            self._requests[request_id] = (payee, amount, result)
            return result

    def _violation(self, payee, amount):
        if type(amount) is not int or amount <= 0:
            return "invalid_amount"
        if amount > self.balance:
            return "insufficient_balance"
        p = self.policy
        if p is None:
            return ""
        if self._clock() >= p.expires_at:
            return "delegation_expired"
        if payee not in p.allowed_payees:
            return "payee_not_allowed"
        if amount > p.per_payment_limit:
            return "over_payment_limit"
        if len(self.ledger) >= p.max_payments:
            return "over_payment_count"
        if sum(a for _, a in self.ledger) + amount > p.total_limit:
            return "over_total_limit"
        return ""

    def _execute(self, payee, amount):
        self.balance -= amount
        self.ledger.append((payee, amount))
        return Result("paid")
