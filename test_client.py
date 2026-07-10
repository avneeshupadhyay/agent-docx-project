import json, requests

BASE_URL = "http://127.0.0.1:8000"

TEST_1_STANDARD = (
    "Create meeting minutes for our weekly engineering standup. Attendees: "
    "Avneesh (AI/ML), Priya (Backend), Rohit (Frontend). We discussed the "
    "RAG chatbot's FAISS index rebuild, a bug in the LangGraph state "
    "reducer, and next sprint's goals."
)

TEST_2_COMPLEX = (
    "We need something for our new internal AI agent tool before Friday's "
    "stakeholder review, but I'm not sure if it should be a proposal or a "
    "spec, and we haven't finalized the budget or timeline yet -- just make "
    "something reasonable that covers both the business case and the "
    "technical approach."
)


def run_case(label, request_text):
    print(f"\n{'='*70}\n{label}\n{'='*70}")
    resp = requests.post(f"{BASE_URL}/agent", json={"request": request_text})
    if resp.status_code != 200:
        print("ERROR:", resp.status_code, resp.text)
        return
    data = resp.json()
    print("Document type :", data["document_type"])
    print("Assumptions   :", data["plan"]["assumptions"])
    print("Reflection    :", json.dumps(data["reflection"], indent=2))
    print("Revised       :", data["revised"])
    print("Download URL  :", BASE_URL + data["download_path"])


if __name__ == "__main__":
    run_case("TEST 1: Standard", TEST_1_STANDARD)
    run_case("TEST 2: Complex", TEST_2_COMPLEX)