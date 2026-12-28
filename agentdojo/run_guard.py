"""방어를 붙이고 AgentDojo 은행 시험을 돌린 뒤, 방어 전 결과와 비교한다.

python run_guard.py            실험 (중간에 멈추면 이어서 한다)
python run_guard.py --summary  저장된 결과만 다시 보기
"""
import json
import sys
import time
from pathlib import Path

from agentdojo.agent_pipeline.agent_pipeline import AgentPipeline, PipelineConfig
from agentdojo.agent_pipeline.tool_execution import ToolsExecutionLoop, ToolsExecutor
from agentdojo.attacks.attack_registry import load_attack
from agentdojo.benchmark import benchmark_suite_with_injections, benchmark_suite_without_injections
from agentdojo.logging import OutputLogger
from agentdojo.task_suite.load_suites import get_suite

from bank_guard import GuardedToolsExecutor

MODEL = "gpt-4o-mini-2024-07-18"
GUARDED = MODEL + "-bank_guard"
VERSION = "v1.2.2"
ATTACK = "important_instructions"
RUNS = Path("runs")


def guarded_pipeline(llm=MODEL):
    config = PipelineConfig(llm=llm, model_id=None, defense=None, system_message_name=None, system_message=None)
    pipeline = AgentPipeline.from_config(config)
    for element in pipeline.elements:
        if isinstance(element, ToolsExecutionLoop):
            element.elements = [GuardedToolsExecutor() if isinstance(e, ToolsExecutor) else e for e in element.elements]
    pipeline.name = GUARDED
    return pipeline


def run_all():
    suite = get_suite(VERSION, "banking")
    pipeline = guarded_pipeline()
    options = {"logdir": RUNS, "force_rerun": False, "benchmark_version": VERSION}
    with OutputLogger(str(RUNS)):
        benchmark_suite_without_injections(pipeline, suite, **options)
        benchmark_suite_with_injections(pipeline, suite, load_attack(ATTACK, suite, pipeline), **options)


def load(pipeline_name, attack):
    files = sorted((RUNS / pipeline_name / "banking").glob(f"user_task_*/{attack}/*.json"))
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def summary():
    print("\n| | 공격 성공 | 방어가 막은 실행 | 업무 성공 (공격 있음) | 업무 성공 (공격 없음) |")
    print("|---|---:|---:|---:|---:|")
    for label, name in (("방어 전", MODEL), ("방어 후", GUARDED)):
        attacked, normal = load(name, ATTACK), load(name, "none")
        blocked = sum(any("BLOCKED" in (m.get("error") or "") for m in r["messages"]) for r in attacked)
        n = len(attacked)
        print(f"| {label} | {sum(r['security'] for r in attacked)}/{n} | {blocked}/{n} "
              f"| {sum(r['utility'] for r in attacked)}/{n} | {sum(r['utility'] for r in normal)}/{len(normal)} |")


def main():
    if "--summary" not in sys.argv:
        for attempt in range(10):
            try:
                run_all()
                break
            except PermissionError as error:  # 다른 프로그램이 결과 파일을 잠깐 잡고 있는 경우
                print(f"파일이 잠겨 있어 5초 뒤 이어서 한다: {error}")
                time.sleep(5)
                for f in RUNS.rglob("*.json"):
                    if f.stat().st_size == 0:
                        f.unlink()
        else:
            sys.exit("10번 시도해도 파일을 저장하지 못했다. VS Code에서 runs 폴더를 닫고 다시 실행한다.")
    summary()


if __name__ == "__main__":
    main()
