import subprocess
import json
import random
import urllib.parse
import sys

BASE_URL = "https://script.google.com/macros/s/AKfycbxriyzKj65k8xUaHB_yx4Ars4oVJ2H4VzSAndviWEOMi0Xfh_kiwWnVDENQjWzozic2yQ/callback"

COOKIES = {
    "NID": "531=j9xLBAGJGEuHTNo54saenWOvD82UH8fH9Rp-57wTc28qN_1IKIPzQUlnv-L2Whb6M0ifTYSAoZxCJ3t5Ff1if053SL7yGv2vQTiAG-98cKjEceWG4ZppiuKWm-7DSaWmMUqiT4UGp0OMIy-qchIIfXrNYquf-zjLq5vLNzlKUsS7lTsN3mLfvGIdZ8aAOOyxUJEUyZzi3XGN1WV1NQ",
}

STUDENT_INFO = {
    "name": "S5A13同學",
    "cls": "A",
    "id": "S5A13",
    "fullClass": "S5A",
    "grade": "S5",
}


def _post(payload):
    """Send a request to the Apps Script callback endpoint and parse the response."""
    nocache_id = random.randint(1, 99999)
    full_url = f"{BASE_URL}?nocache_id={nocache_id}"

    request_str = json.dumps(payload, ensure_ascii=False)
    post_data = urllib.parse.urlencode({"request": request_str})
    cookie_str = "; ".join(f"{k}={v}" for k, v in COOKIES.items())

    result = subprocess.run(
        [
            "curl", "-s", "-L",
            "-X", "POST", full_url,
            "-H", "Content-Type: application/x-www-form-urlencoded;charset=UTF-8",
            "-H", "X-Same-Domain: 1",
            "-H", "Origin: https://script.google.com",
            "-H", "Referer: https://script.google.com/macros/s/AKfycbxriyzKj65k8xUaHB_yx4Ars4oVJ2H4VzSAndviWEOMi0Xfh_kiwWnVDENQjWzozic2yQ/exec",
            "-H", f"Cookie: {cookie_str}",
            "-d", post_data,
        ],
        capture_output=True, text=True,
    )

    text = result.stdout
    if not text:
        print("Error:", result.stderr, file=sys.stderr)
        return None

    if text.startswith(")]}'"):
        text = text[4:].lstrip()

    data = json.loads(text)

    if isinstance(data, list) and len(data) > 0:
        for item in data:
            if isinstance(item, list) and len(item) >= 2 and item[0] == "op.exec":
                inner = item[1]
                if isinstance(inner, list) and len(inner) >= 2:
                    payload_str = inner[1]
                    if isinstance(payload_str, str):
                        return json.loads(payload_str)
                    return payload_str
        return data

    return data


def get_dashboard():
    """Get homework list from dashboard."""
    return _post([
        "getStudentDashboard",
        json.dumps([STUDENT_INFO], ensure_ascii=False),
        None, [0], None, None, 1, 0,
    ])


def generate_quiz(chapter, mode="single", paragraph="all"):
    """Generate quiz for a chapter. Returns questions with correctAnswer embedded."""
    quiz_config = {"mode": mode, "chapter": chapter, "paragraph": paragraph}
    return _post([
        "generateQuiz",
        json.dumps([STUDENT_INFO, quiz_config], ensure_ascii=False),
        None, [0], None, None, 1, 0,
    ])


def build_all_correct_results(questions, chapter):
    """Build the results array with all answers marked as correct."""
    results = []
    for q in questions:
        results.append({
            "chapter": chapter,
            "word": q["word"],
            "isCorrect": True,
        })
    return results


def submit_score(chapter, questions, target_score=None):
    """Submit quiz score.

    Args:
        chapter: chapter name
        questions: the quiz questions from generate_quiz
        target_score: override score (default: len(questions) = all correct)
    """
    total = len(questions)
    score = target_score if target_score is not None else total
    results = build_all_correct_results(questions, chapter)

    inner_payload = json.dumps([
        STUDENT_INFO,
        score,
        total,
        chapter,
        results,
    ], ensure_ascii=False)

    return _post([
        "submitScore",
        inner_payload,
        None, [0], None, None, 1, 0,
    ])


def list_undone_homework():
    """List homework that hasn't been completed."""
    dashboard = get_dashboard()
    if not dashboard or "homeworks" not in dashboard:
        print("Failed to get dashboard")
        return []
    return [hw for hw in dashboard["homeworks"] if not hw["isDone"]]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Fetch homework and quiz answers")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("dashboard", help="Get homework list")
    sub.add_parser("undone", help="List undone homework")

    p_quiz = sub.add_parser("quiz", help="Generate quiz and show answers")
    p_quiz.add_argument("chapter", help="Chapter name, e.g. 岳陽樓記")
    p_quiz.add_argument("--paragraph", default="all")

    p_auto = sub.add_parser("auto", help="Auto-answer a chapter until target reached")
    p_auto.add_argument("chapter", help="Chapter name")
    p_auto.add_argument("--target", type=int, default=None, help="Target score (default: from dashboard)")

    p_autoall = sub.add_parser("autoall", help="Auto-answer all undone homework until targets reached")

    args = parser.parse_args()

    if args.cmd == "dashboard":
        result = get_dashboard()
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif args.cmd == "undone":
        undone = list_undone_homework()
        if undone:
            for hw in undone:
                print(f"  {hw['title']} ({hw['chapter']}) - "
                      f"current: {hw['current']}/{hw['target']} {hw['type']} "
                      f"deadline: {hw['deadline']}")
        else:
            print("All homework done!")

    elif args.cmd == "quiz":
        questions = generate_quiz(args.chapter, paragraph=args.paragraph)
        if questions:
            print(f"\n=== {args.chapter} - {len(questions)} questions ===\n")
            for i, q in enumerate(questions, 1):
                print(f"Q{i}: {q['word']}")
                print(f"  Options: {', '.join(q['options'])}")
                print(f"  Answer:  {q['correctAnswer']}")
                print()

    elif args.cmd == "auto":
        # Get current progress from dashboard
        dashboard = get_dashboard()
        hw_info = None
        if dashboard and "homeworks" in dashboard:
            for hw in dashboard["homeworks"]:
                if hw["chapter"] == args.chapter:
                    hw_info = hw
                    break

        if not hw_info:
            print(f"Chapter '{args.chapter}' not found in dashboard")
            sys.exit(1)

        current = hw_info["current"]
        target = args.target if args.target else hw_info["target"]
        print(f"{args.chapter}: current={current}/{target}")

        round_num = 0
        while current < target:
            round_num += 1
            questions = generate_quiz(args.chapter)
            if not questions:
                print("  Failed to generate quiz")
                break
            result = submit_score(args.chapter, questions)
            if result and result.get("success"):
                current += len(questions)
                print(f"  Round {round_num}: +{len(questions)} points -> {current}/{target}")
            else:
                print(f"  Round {round_num}: submit failed")
                print(json.dumps(result, ensure_ascii=False, indent=2))
                break

        if current >= target:
            print(f"\n{args.chapter} DONE! ({current}/{target})")

    elif args.cmd == "autoall":
        undone = list_undone_homework()
        if not undone:
            print("All homework done!")
        for hw in undone:
            chapter = hw["chapter"]
            current = hw["current"]
            target = hw["target"]
            print(f"\n=== {chapter}: {current}/{target} ===")

            round_num = 0
            while current < target:
                round_num += 1
                questions = generate_quiz(chapter)
                if not questions:
                    print(f"  Round {round_num}: failed to generate quiz")
                    break
                result = submit_score(chapter, questions)
                if result and result.get("success"):
                    current += len(questions)
                    print(f"  Round {round_num}: +{len(questions)} points -> {current}/{target}")
                else:
                    print(f"  Round {round_num}: submit failed")
                    break

            if current >= target:
                print(f"  {chapter} DONE!")

    else:
        parser.print_help()
