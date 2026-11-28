import json
from pathlib import Path

QUESTIONS_PATH = Path(__file__).parent / "questions.json"


def load_questions(path: Path = QUESTIONS_PATH) -> list[dict]:
    """Load evaluation questions from JSON."""
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def evaluate() -> None:
    """Run evaluation over the question dataset."""
    questions = load_questions()
    print(f"Loaded {len(questions)} evaluation questions.")
    # TODO: Query retrieval/chat pipeline and compute precision, recall, and faithfulness metrics.
    for item in questions:
        print(f"- [{item['id']}] {item['question']}")


if __name__ == "__main__":
    evaluate()
