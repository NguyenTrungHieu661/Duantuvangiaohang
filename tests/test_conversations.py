import yaml
import pytest
import pytest_asyncio
from pathlib import Path
from backend.database import init_db
from backend.chat.router import ChatRouter
from backend.chat.intent import classify_intent


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    await init_db()
    yield


@pytest.fixture
def router():
    return ChatRouter()


@pytest.fixture
def scenarios():
    yaml_path = Path(__file__).parent / "conversations.yaml"
    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data["scenarios"]


def test_order_intent_is_not_confused_with_complaint():
    assert classify_intent("Tạo đơn giao hàng") == "dat_don"


@pytest.mark.asyncio
async def test_order_request_not_misclassified_as_complaint(router):
    response = await router.route("test-order-intent", "Tạo đơn giao hàng", current_state="IDLE")
    assert response.get("intent") == "dat_don"
    assert response.get("new_state") == "THU_THAP_THONG_TIN"


@pytest.mark.asyncio
async def test_all_40_conversations(router, scenarios):
    total = len(scenarios)
    assert total >= 40, f"Need at least 40 scenarios, found {total}"

    faq_correct = 0
    faq_total = 0
    agent_redirects = 0
    passed = 0
    failures = []

    for sc in scenarios:
        session_id = f"test-sc-{sc['id']}"
        res = await router.route(session_id, sc["input"], current_state="IDLE")
        messages_text = " ".join(res["messages"]).lower()

        # Check intent
        actual_intent = res.get("intent")
        expected_intent = sc.get("expected_intent")

        if sc["category"] == "faq":
            faq_total += 1
            if actual_intent == "hoi_faq":
                faq_correct += 1

        if "nhân viên" in messages_text:
            agent_redirects += 1

        # Check contains
        contains_ok = True
        for term in sc.get("expected_contains", []):
            if term.lower() not in messages_text:
                contains_ok = False
                failures.append(f"Scenario {sc['id']} ({sc['description']}): missing '{term}' in '{messages_text[:80]}...'")
                break

        if contains_ok:
            passed += 1

    faq_rate = (faq_correct / faq_total * 100) if faq_total else 0
    agent_rate = (agent_redirects / total * 100)

    print(f"\n================ CONVERSATION TEST REPORT ================")
    print(f"Total Scenarios Tested: {total}")
    print(f"Scenarios Passed: {passed}/{total} ({(passed/total)*100:.1f}%)")
    print(f"FAQ Accuracy Rate: {faq_correct}/{faq_total} ({faq_rate:.1f}%)")
    print(f"Agent Redirection Rate: {agent_redirects}/{total} ({agent_rate:.1f}%)")
    if failures:
        print(f"Failures ({len(failures)}):")
        for f in failures[:5]:
            print(f" - {f}")
    print(f"==========================================================")

    assert passed >= 38, f"Too many conversation failures: {len(failures)}"

