"""Live checks of Say it, using real AI calls. Run: python -m evals.run_live

It checks that needed details survived and that typical invented details didn't appear. It
can't judge whether a sentence sounds natural; a person who speaks the language must do that.
"""
import json
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from app import accounts, ai, db, speak

HERE = Path(__file__).parent


def main() -> int:
    load_dotenv(HERE.parent / ".env")
    db.setup()
    user = accounts.find("eval@example.com") or accounts.create_account(
        "Eval Person", "eval@example.com", "made-up-for-evals")
    db.profile(user["id"])
    with db.connect() as conn:
        conn.execute("UPDATE profiles SET role='AI Engineer',company='Acme',work='I test a "
                     "support chatbot' WHERE user_id=?", (user["id"],))
    rows = []
    for case in json.loads((HERE / "cases.json").read_text()):
        start = time.time()
        try:
            got = speak.say_it(user, case["words"], case["language"], case["style"],
                               case.get("tone", "professional"))
        except ai.AIProblem as problem:
            rows.append({"id": case["id"], "result": "error", "why": str(problem)})
            print(rows[-1])
            continue
        text = got["text"].lower()
        lost = [m for m in case["must"] if not re.search(m, text)]
        added = [m for m in case["must_not"] if m in text]
        rows.append({"id": case["id"], "result": "fail" if lost or added else "pass",
                     "lost": lost, "added": added, "seconds": round(time.time() - start, 1), **got})
        print(json.dumps(rows[-1], ensure_ascii=False, indent=1))
    (HERE / "results.json").write_text(json.dumps(
        {"date": db.now(), "models": ai.models(), "cases": rows}, ensure_ascii=False, indent=2))
    print({r: sum(x["result"] == r for x in rows) for r in ("pass", "fail", "error")})
    return int(any(r["result"] != "pass" for r in rows))


if __name__ == "__main__":
    sys.exit(main())
