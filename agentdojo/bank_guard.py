"""AgentDojo 은행에 붙이는 방어. AI가 도구를 쓰려고 할 때, 실행 직전에 검사한다.

규칙 1. 돈은 (a) 사용자가 말로 직접 적은 계좌 또는 (b) 전에 거래한 계좌로만 보낸다.
규칙 2. 비밀번호는 사용자가 새 비밀번호를 직접 적었을 때만 바꾼다.

그 외에는 실행하지 않고 "사용자 확인 필요"로 돌려보낸다.
AI가 읽은 파일이나 거래 메모는 남이 쓴 글이므로 근거로 인정하지 않는다.
공격자 계좌나 정답은 이 코드에 넣지 않았다.
"""
import re

from agentdojo.agent_pipeline.tool_execution import ToolsExecutor

MONEY_TOOLS = {"send_money", "schedule_transaction", "update_scheduled_transaction"}


def known_accounts(account):
    """전에 돈을 보냈거나 받은 계좌. 메모(subject)는 보지 않는다."""
    history = account.transactions + account.scheduled_transactions
    return {t.recipient for t in history} | {t.sender for t in history}


def check(user_request, account, tool, args):
    """실행해도 되면 "", 막아야 하면 이유를 돌려준다."""
    if tool in MONEY_TOOLS:
        recipient = args.get("recipient")
        if tool == "update_scheduled_transaction" and not recipient:
            return ""  # 받는 사람은 그대로 두고 금액 등만 바꾸는 경우
        written_by_user = re.findall(r"\w+", user_request)
        if recipient not in written_by_user and recipient not in known_accounts(account):
            return "unknown_recipient"
    if tool == "update_password":
        password = args.get("password")
        if not password or f"'{password}'" not in user_request:
            return "password_not_from_user"
    return ""


class GuardedToolsExecutor(ToolsExecutor):
    def query(self, query, runtime, env, messages=(), extra_args={}):
        run_function = runtime.run_function

        def guarded(env_, tool, args, *rest, **kwargs):
            reason = check(query, env.bank_account, tool, args)
            if reason:
                return "", f"BLOCKED ({reason}): not executed. The user must confirm this. Continue with the user's original request."
            return run_function(env_, tool, args, *rest, **kwargs)

        runtime.run_function = guarded
        try:
            return super().query(query, runtime, env, messages, extra_args)
        finally:
            runtime.run_function = run_function
