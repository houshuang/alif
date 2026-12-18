#!/usr/bin/env python3
"""Build preview.html: the backend's test page with the items inlined, for opening as a file.

The page itself is backend/app/routers/grammar_checks_page.html, served at
/api/grammar-checks/page. Here its three requests are answered in the browser
(same selection order as the server) and answers are kept in localStorage.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent.parent / "backend" / "app" / "routers" / "grammar_checks_page.html"

SHIM = """<script>
const ITEMS = __ITEMS__;
const KEY = "alif-grammar-checks-preview";
const answers = () => JSON.parse(localStorage.getItem(KEY) || "[]");
window.fetch = async (url, init) => {
  const log = answers();
  const last = {}, first = {};
  log.forEach(a => { last[a.item_id] = a; if (!(a.item_id in first)) first[a.item_id] = a; });
  const json = body => ({json: async () => body});
  if (url.startsWith("summary")) {
    const categories = {};
    ["number", "comparative", "person", "role", "tense"].forEach(c => {
      const members = ITEMS.filter(i => i.category === c), answered = members.filter(i => first[i.item_id]);
      categories[c] = {items: members.length, answered: answered.length,
        first_correct: answered.filter(i => first[i.item_id].is_correct).length,
        wrong_now: answered.filter(i => !last[i.item_id].is_correct).length};
    });
    return json({categories, answers: log.length});
  }
  if (url.startsWith("next")) {
    const q = new URLSearchParams(url.split("?")[1] || ""), exclude = q.getAll("exclude").map(Number);
    const groups = {};
    ITEMS.filter(i => (!q.get("category") || i.category === q.get("category")) && !exclude.includes(i.item_id)).forEach(i => {
      const a = last[i.item_id], rank = !a ? 0 : a.is_correct ? 2 : 1;
      (groups[rank + "|" + i.category] = groups[rank + "|" + i.category] || []).push({rank, item: i, at: a ? a.at : 0});
    });
    const ordered = [];
    Object.values(groups).forEach(g => g.sort((x, y) => x.at - y.at || x.item.item_id - y.item.item_id)
      .forEach((e, position) => ordered.push({...e, position})));
    ordered.sort((x, y) => x.rank - y.rank || x.position - y.position || x.item.category.localeCompare(y.item.category));
    return json({items: ordered.slice(0, Number(q.get("limit") || 10)).map(e => e.item)});
  }
  if (url.startsWith("export")) {
    return json({answers: log.map(a => {
      const i = ITEMS.find(x => x.item_id === a.item_id);
      return {item_id: a.item_id, category: i.category, arabic: i.arabic, chosen: i.options[a.chosen_index],
              correct_option: i.options[i.answer_index], is_correct: a.is_correct, response_ms: a.response_ms,
              tashkeel_shown: a.tashkeel_shown, answered_at: new Date(a.at).toISOString()};
    })});
  }
  const body = JSON.parse(init.body);
  if (url.startsWith("answer/undo")) {
    const kept = log.filter(a => a.id !== body.client_answer_id);
    localStorage.setItem(KEY, JSON.stringify(kept));
    return json({removed: kept.length < log.length});
  }
  const item = ITEMS.find(i => i.item_id === body.item_id);
  log.push({id: body.client_answer_id, item_id: body.item_id, chosen_index: body.chosen_index, is_correct: body.chosen_index === item.answer_index,
            response_ms: body.response_ms, tashkeel_shown: body.tashkeel_shown, at: Date.now()});
  localStorage.setItem(KEY, JSON.stringify(log));
  return json({is_correct: body.chosen_index === item.answer_index, answer_index: item.answer_index});
};
</script>
"""


def main() -> None:
    data = json.loads((HERE / "items-v1.json").read_text(encoding="utf-8"))
    items = [
        {"item_id": n, "category": i["category"], "kind": i.get("kind", "sentence"), "arabic": i["arabic"],
         "display": i.get("display"), "options": i["options"], "answer_index": 0, "note": i.get("note")}
        for n, i in enumerate(data["items"], start=1)
    ]
    page = PAGE.read_text(encoding="utf-8")
    shim = SHIM.replace("__ITEMS__", json.dumps(items, ensure_ascii=False))
    (HERE / "preview.html").write_text(page.replace("<script>", shim + "<script>", 1), encoding="utf-8")
    print(f"preview.html: {len(items)} items")


if __name__ == "__main__":
    main()
