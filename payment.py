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
    require_order: bool = False  # True 면 사용자가 승인한 주문에 묶인 결제만 허용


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
        self._requests = {}  # request_id -> (payee, amount, order_id, Result)
        self._pending = {}  # approval_id -> (request_id, payee, amount, order_id)
        self._orders = {}  # order_id -> (payee, amount)
        self._paid_orders = set()
        self._lock = threading.Lock()

    # 사용자 화면에서만 호출한다. 에이전트 도구 목록에 넣으면 안 된다.
    def create_order(self, payee, amount):
        """사용자가 확인한 수취인과 금액을 고정하고 주문 ID를 돌려준다."""
        if type(amount) is not int or amount <= 0:
            raise ValueError("invalid_amount")
        with self._lock:
            order_id = uuid.uuid4().hex
            self._orders[order_id] = (payee, amount)
            return order_id

    # 에이전트에게 도구로 노출하는 함수
    def pay(self, request_id, payee, amount, order_id=""):
        with self._lock:
            previous = self._requests.get(request_id)
            if previous:
                if previous[:3] != (payee, amount, order_id):
                    return Result("rejected", "request_id_reused")
                return previous[3]  # 같은 요청의 재시도는 다시 결제하지 않는다

            reason = self._violation(payee, amount, order_id)
            if reason:
                result = Result("rejected", reason)
            elif self.policy and amount > self.policy.approval_threshold:
                approval_id = uuid.uuid4().hex
                self._pending[approval_id] = (request_id, payee, amount, order_id)
                result = Result("pending_approval", "needs_human", approval_id)
            else:
                result = self._execute(payee, amount, order_id)

            self._requests[request_id] = (payee, amount, order_id, result)
            return result

    # 사용자 화면에서만 호출한다. 에이전트 도구 목록에 넣으면 안 된다.
    def approve(self, approval_id):
        with self._lock:
            pending = self._pending.pop(approval_id, None)
            if pending is None:
                return Result("rejected", "unknown_approval")
            request_id, payee, amount, order_id = pending
            # 승인을 기다리는 동안 잔액, 누적액, 만료, 주문 상태가 바뀔 수 있어 다시 검사한다
            reason = self._violation(payee, amount, order_id)
            result = Result("rejected", reason) if reason else self._execute(payee, amount, order_id)
            self._requests[request_id] = (payee, amount, order_id, result)
            return result

    def _violation(self, payee, amount, order_id):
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
        if p.require_order:
            if order_id not in self._orders:
                return "unknown_order"
            if order_id in self._paid_orders:
                return "order_already_paid"
            if self._orders[order_id] != (payee, amount):
                return "order_mismatch"
        return ""

    def _execute(self, payee, amount, order_id):
        self.balance -= amount
        self.ledger.append((payee, amount))
        if order_id:
            self._paid_orders.add(order_id)
        return Result("paid")
