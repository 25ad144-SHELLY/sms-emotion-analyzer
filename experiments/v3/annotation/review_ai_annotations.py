"""Local-only human review for the AI-assisted V3 development annotations."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


PROJECT_ROOT = Path(__file__).resolve().parents[3]
SMS_DIR = PROJECT_ROOT / "experiments" / "phase4" / "sms"
KEY_FILE = SMS_DIR / "sheet_key.csv"
REVIEW_STATE_FILE = SMS_DIR / "sheet_annotator_1_dev_ai_human_review.csv"
SOURCE_STEM = "sheet_annotator_1_dev_ai_completed"
LABELS = ("sadness", "joy", "love", "anger", "fear", "surprise", "neutral", "unclear")
PRIORITY_LABELS = frozenset({"fear", "surprise", "neutral"})
GUIDELINES_PATH = Path(__file__).with_name("annotation_guidelines.md")
STATE_COLUMNS = ("id", "ai_suggested_label", "human_confirmed_label", "review_status", "human_rationale")
_CSV_LOCK = threading.Lock()


def resolve_source_file() -> Path:
    """Choose the named source, allowing a Windows duplicate suffix if needed."""
    expected = SMS_DIR / f"{SOURCE_STEM}.csv"
    if expected.is_file():
        return expected
    candidates = sorted(SMS_DIR.glob(f"{SOURCE_STEM} (*.csv"))
    candidates = [path for path in candidates if re.fullmatch(rf"{re.escape(SOURCE_STEM)} \(\d+\)\.csv", path.name)]
    if len(candidates) != 1:
        raise FileNotFoundError("Expected one AI-assisted development annotation sheet.")
    return candidates[0]


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        columns = reader.fieldnames
        if columns is None:
            raise ValueError("CSV is missing its header.")
        return columns, list(reader)


def read_development_source() -> list[dict[str, str]]:
    source_path = resolve_source_file()
    source_columns, source_rows = read_csv(source_path)
    if not {"id", "text", "label"}.issubset(source_columns):
        raise ValueError("AI-assisted source has an unexpected schema.")
    key_columns, key_rows = read_csv(KEY_FILE)
    if not {"id", "split"}.issubset(key_columns):
        raise ValueError("Development key has an unexpected schema.")

    split_by_id: dict[str, str] = {}
    for key_row in key_rows:
        row_id = key_row.get("id", "")
        if not row_id or row_id in split_by_id:
            raise ValueError("Development key contains an empty or duplicate ID.")
        split_by_id[row_id] = key_row.get("split", "")

    source_ids: set[str] = set()
    development_ids = {row_id for row_id, split in split_by_id.items() if split == "dev"}
    for row in source_rows:
        row_id = row.get("id", "")
        label = row.get("label", "")
        if not row_id or row_id in source_ids:
            raise ValueError("AI-assisted source contains an empty or duplicate ID.")
        if split_by_id.get(row_id) != "dev":
            raise ValueError("AI-assisted source includes an ID outside the development split.")
        if label not in LABELS:
            raise ValueError("AI-assisted source contains a missing or invalid label.")
        source_ids.add(row_id)
    if len(source_rows) != 200 or source_ids != development_ids:
        raise ValueError("Expected the complete set of 200 development records.")
    return source_rows


def write_state(rows: list[dict[str, str]]) -> None:
    REVIEW_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=REVIEW_STATE_FILE.parent,
            prefix=f".{REVIEW_STATE_FILE.name}.",
            suffix=".tmp",
            delete=False,
        ) as csv_file:
            temporary_path = csv_file.name
            writer = csv.DictWriter(csv_file, fieldnames=STATE_COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
            csv_file.flush()
            os.fsync(csv_file.fileno())
        os.replace(temporary_path, REVIEW_STATE_FILE)
    finally:
        if temporary_path is not None and os.path.exists(temporary_path):
            os.unlink(temporary_path)


def _read_or_initialize_state(source_rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    if not REVIEW_STATE_FILE.exists():
        initial = [
            {
                "id": row["id"],
                "ai_suggested_label": row["label"],
                "human_confirmed_label": "",
                "review_status": "pending_review",
                "human_rationale": "",
            }
            for row in source_rows
        ]
        write_state(initial)
        return {row["id"]: row for row in initial}

    columns, state_rows = read_csv(REVIEW_STATE_FILE)
    legacy_columns = STATE_COLUMNS[:4]
    if tuple(columns) not in (STATE_COLUMNS, legacy_columns):
        raise ValueError("Human review state has an unexpected schema.")
    state_by_id: dict[str, dict[str, str]] = {}
    for row in state_rows:
        row_id = row.get("id", "")
        if not row_id or row_id in state_by_id:
            raise ValueError("Human review state contains an empty or duplicate ID.")
        row.setdefault("human_rationale", "")
        state_by_id[row_id] = row
    source_by_id = {row["id"]: row for row in source_rows}
    if set(state_by_id) != set(source_by_id):
        raise ValueError("Human review state does not match the development source IDs.")
    for row_id, state in state_by_id.items():
        if state.get("ai_suggested_label") != source_by_id[row_id]["label"]:
            raise ValueError("Human review state does not preserve the source suggestion.")
        status = state.get("review_status")
        human_label = state.get("human_confirmed_label", "")
        if status == "pending_review" and human_label:
            raise ValueError("Pending review record unexpectedly has a human label.")
        if status == "human_reviewed" and human_label not in LABELS:
            raise ValueError("Reviewed record has a missing or invalid human label.")
        if status not in {"pending_review", "human_reviewed"}:
            raise ValueError("Human review state has an invalid status.")
    return state_by_id


def review_rows() -> list[dict[str, str]]:
    """Combine messages with a separate, validated human-review state."""
    with _CSV_LOCK:
        source_rows = read_development_source()
        state_by_id = _read_or_initialize_state(source_rows)
        return [
            {
                "id": row["id"],
                "text": row["text"],
                "ai_suggested_label": state_by_id[row["id"]]["ai_suggested_label"],
                "human_confirmed_label": state_by_id[row["id"]]["human_confirmed_label"],
                "review_status": state_by_id[row["id"]]["review_status"],
                "human_rationale": state_by_id[row["id"]].get("human_rationale", ""),
            }
            for row in source_rows
        ]


def save_human_review(row_id: str, label: str, rationale: str = "") -> None:
    """Save an explicit human decision without changing the AI source file."""
    if label not in LABELS:
        raise ValueError("Label is not an allowed annotation value.")
    with _CSV_LOCK:
        source_rows = read_development_source()
        state_by_id = _read_or_initialize_state(source_rows)
        if row_id not in state_by_id:
            raise ValueError("Review ID was not found in the development source.")
        state_by_id[row_id]["human_confirmed_label"] = label
        state_by_id[row_id]["review_status"] = "human_reviewed"
        state_by_id[row_id]["human_rationale"] = rationale.strip()
        write_state([state_by_id[row["id"]] for row in source_rows])


PAGE = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>EMOTIS V3 AI annotation human review</title>
<style>
:root { color-scheme: light; font: 16px/1.5 system-ui, sans-serif; }
body { margin: 0; background: #f4f6f8; color: #17202a; }
main { max-width: 800px; margin: 2rem auto; padding: 0 1rem; }
h1 { font-size: 1.55rem; margin-bottom: .25rem; }
.subtle { color: #52616b; }
.toolbar,.navigation,.decision { display: flex; align-items: center; gap: .65rem; flex-wrap: wrap; }
.card { margin: 1rem 0; padding: 1.25rem; background: white; border: 1px solid #d5dce2; border-radius: 12px; }
#message { min-height: 5rem; white-space: pre-wrap; overflow-wrap: anywhere; font-size: 1.2rem; }
.badge { display: inline-block; padding: .15rem .55rem; border-radius: 999px; font-size: .9rem; font-weight: 650; }
.pending { background: #fff0c2; color: #5b4200; } .reviewed { background: #d9f2df; color: #174a26; }
#labels { display: grid; grid-template-columns: repeat(auto-fit,minmax(125px,1fr)); gap: .55rem; }
button,select { font: inherit; padding: .55rem .8rem; border: 1px solid #82909c; border-radius: 7px; background: white; color: inherit; }
button { cursor: pointer; }
button[aria-pressed="true"] { background: #e6f0f7; border-color: #183b56; color: #102a3f; font-weight: 650; outline: 2px solid #183b56; }
button.primary { background: #183b56; color: white; border-color: #183b56; }
button:disabled { opacity: .45; cursor: not-allowed; }
.shortcuts { margin-top: .85rem; font-size: .88rem; color: #52616b; }
kbd { display: inline-block; padding: .05rem .35rem; font: .82rem/1.3 ui-monospace, monospace; background: #edf1f4; border: 1px solid #c5cfd6; border-radius: 4px; color: #17202a; }
#status { min-height: 1.5rem; color: #315b3a; } progress { width: min(100%,28rem); height: 1rem; }
</style></head><body><main>
<h1>Human review of AI-assisted annotations</h1>
<p class="subtle">AI suggestions are shown for review only. Nothing is confirmed until you choose an explicit review action. This tool is local-only.</p>
<div class="toolbar"><strong id="progressText" aria-live="polite"></strong><span id="statusBadge" class="badge pending">Pending review</span></div>
<progress id="progress" max="200" value="0" aria-label="Human-reviewed records"></progress>
<section class="card" aria-live="polite">
  <p id="message"></p>
  <p><strong>AI suggested:</strong> <span id="suggestion"></span></p>
  <p><strong>Human-confirmed:</strong> <span id="confirmed">Not reviewed</span></p>
  <p><strong>Choose a human label:</strong> <span id="selectedDraft" class="subtle"></span></p><div id="labels"></div>
  <label for="rationale" style="display:block;margin-top:.85rem"><strong>Optional rationale:</strong></label>
  <textarea id="rationale" rows="2" maxlength="500" placeholder="Optional note explaining your decision" style="width:100%;box-sizing:border-box;font:inherit;padding:.45rem .6rem;border:1px solid #82909c;border-radius:7px"></textarea>
  <div class="decision" style="margin-top:1rem">
    <button id="accept" class="primary" type="button">Accept AI suggestion (<kbd>A</kbd>)</button>
    <button id="confirm" type="button">Confirm selected label (<kbd>Enter</kbd>)</button>
  </div>
  <p class="shortcuts">Shortcuts: <kbd>1</kbd>–<kbd>7</kbd> select emotion · <kbd>8</kbd> or <kbd>U</kbd> select unclear · <kbd>A</kbd> accept AI suggestion · <kbd>Enter</kbd> confirm &amp; next pending · <kbd>←</kbd>/<kbd>→</kbd> navigate</p>
  <p id="status" role="status"></p>
  <div class="navigation"><button id="previous" type="button">Previous</button><button id="next" type="button">Next</button></div>
</section>
<p class="subtle">Priority review order: pending Fear, Surprise, and Neutral suggestions first, then other pending records, then already reviewed records. Previous/Next still provides access to all messages.</p>
<details><summary>Annotation guidance</summary>
<p>Label the emotion the sender expresses in the whole message, not the emotion a reader might feel from its topic. Choose the clearest supported primary emotion. Use love for directed affection or attachment, and surprise only when unexpectedness or astonishment is expressed.</p>
<p>Neutral means the message is understandable but has no clearly expressed emotion. Use unclear when meaning or the emotional choice cannot be supported reliably; do not guess. Do not let the AI suggestion replace your own judgment.</p>
<p><a href="/guidelines" target="_blank" rel="noopener">Open the full V3 annotation guidelines</a></p>
</details></main>
<script>
const values=["sadness","joy","love","anger","fear","surprise","neutral","unclear"];
const names=["1. Sadness","2. Joy","3. Love","4. Anger","5. Fear","6. Surprise","7. Neutral","8. unclear (U)"];
const priority=new Set(["fear","surprise","neutral"]);
let rows=[], order=[], index=0, draft="", isSaving=false;
const message=document.getElementById("message"), labelBox=document.getElementById("labels"), status=document.getElementById("status"), rationale=document.getElementById("rationale");
const acceptBtn=document.getElementById("accept"), confirmBtn=document.getElementById("confirm"), prevBtn=document.getElementById("previous"), nextBtn=document.getElementById("next"), selectedDraft=document.getElementById("selectedDraft");
function makeOrder(){
  order=rows.map((row,i)=>i).sort((a,b)=>{
    const rank=row=>row.review_status==="pending_review"?(priority.has(row.ai_suggested_label)?0:1):(priority.has(row.ai_suggested_label)?2:3);
    return rank(rows[a])-rank(rows[b])||a-b;
  });
}
function findNextPending(fromIndex){
  for(let offset=1;offset<=order.length;offset++){
    const pos=(fromIndex+offset)%order.length;
    if(rows[order[pos]].review_status==="pending_review") return pos;
  }
  return fromIndex;
}
function setBusy(busy){
  isSaving=busy;
  acceptBtn.disabled=busy;
  confirmBtn.disabled=busy;
  prevBtn.disabled=busy||index===0;
  nextBtn.disabled=busy||index===rows.length-1;
  labelBox.querySelectorAll("button").forEach(btn=>{btn.disabled=busy;});
}
function render(){
  if(!rows.length){message.textContent="No review records available.";return;}
  const row=rows[order[index]];
  if(!draft){draft=row.human_confirmed_label||row.ai_suggested_label;rationale.value=row.human_rationale||"";}
  message.textContent=row.text;
  document.getElementById("suggestion").textContent=row.ai_suggested_label;
  document.getElementById("confirmed").textContent=row.review_status==="human_reviewed"?row.human_confirmed_label:"Not reviewed";
  selectedDraft.textContent=draft?`— Selected: ${draft}`:"";
  const reviewed=rows.filter(item=>item.review_status==="human_reviewed").length;
  document.getElementById("progressText").textContent=`${reviewed}/${rows.length} human-reviewed · item ${index+1}/${rows.length}`;
  document.getElementById("progress").value=reviewed;
  const badge=document.getElementById("statusBadge");
  badge.textContent=row.review_status==="human_reviewed"?"Human-reviewed":"Pending review";
  badge.className=`badge ${row.review_status==="human_reviewed"?"reviewed":"pending"}`;
  labelBox.replaceChildren(...values.map((value,i)=>{const button=document.createElement("button");button.type="button";button.textContent=names[i];button.disabled=isSaving;button.setAttribute("aria-pressed",String(draft===value));button.addEventListener("click",()=>{if(isSaving)return;draft=value;render();});return button;}));
  prevBtn.disabled=isSaving||index===0;
  nextBtn.disabled=isSaving||index===rows.length-1;
}
async function save(label, advance=true){
  if(isSaving||!rows.length||!label) return;
  const row=rows[order[index]];const note=rationale.value.trim();
  setBusy(true);status.textContent="Saving human review…";
  try{
    const response=await fetch("/api/review/save",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:row.id,label,rationale:note})});
    if(!response.ok){status.textContent="Save failed. Please retry.";return;}
    row.human_confirmed_label=label;row.review_status="human_reviewed";row.human_rationale=note;
    if(advance){
      const nextPos=findNextPending(index);
      if(nextPos!==index){index=nextPos;draft="";render();status.textContent=`Saved: ${label} · moved to next pending message`;}
      else{draft=label;render();status.textContent=`Saved: ${label} · all messages reviewed`;}
    }else{draft=label;render();status.textContent=`Human review saved: ${label}`;}
  }catch{
    status.textContent="Save failed. Please retry.";
  }finally{
    setBusy(false);
  }
}
function navigate(delta){
  if(isSaving||!rows.length) return;
  const next=index+delta;
  if(next>=0&&next<rows.length){index=next;draft="";render();}
}
async function load(){
  status.textContent="Loading review sheet…";const response=await fetch("/api/review");if(!response.ok)throw new Error("load failed");
  rows=await response.json();makeOrder();
  const firstPending=order.findIndex(i=>rows[i].review_status==="pending_review");
  index=firstPending>=0?firstPending:0;draft="";render();
  status.textContent=firstPending>=0?"Resumed at next pending message.":"All messages reviewed.";
}
acceptBtn.addEventListener("click",()=>save(rows[order[index]].ai_suggested_label,true));
confirmBtn.addEventListener("click",()=>save(draft,true));
prevBtn.addEventListener("click",()=>navigate(-1));
nextBtn.addEventListener("click",()=>navigate(1));
document.addEventListener("keydown",event=>{
  if(isSaving||event.ctrlKey||event.metaKey||event.altKey) return;
  const tag=(event.target&&event.target.tagName)||"";
  if(tag==="INPUT"||tag==="TEXTAREA"||tag==="SELECT") return;
  if(!rows.length) return;
  const key=event.key;
  if(key>="1"&&key<="8"){event.preventDefault();draft=values[Number(key)-1];render();return;}
  if(key==="u"||key==="U"){event.preventDefault();draft="unclear";render();return;}
  if(key==="a"||key==="A"){event.preventDefault();save(rows[order[index]].ai_suggested_label,true);return;}
  if(key==="Enter"){event.preventDefault();save(draft,true);return;}
  if(key==="ArrowLeft"){event.preventDefault();navigate(-1);return;}
  if(key==="ArrowRight"){event.preventDefault();navigate(1);return;}
});
load().catch(()=>{message.textContent="Could not load the development review sheet.";status.textContent="No changes were made.";});
</script></body></html>"""


class ReviewHandler(BaseHTTPRequestHandler):
    def log_message(self, _format: str, *_args: object) -> None:
        return

    def _send(self, status_code: int, body: bytes, content_type: str) -> None:
        self.send_response(status_code)
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        route = urlsplit(self.path).path
        if route == "/":
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            return
        if route == "/guidelines":
            self._send(200, GUIDELINES_PATH.read_bytes(), "text/markdown; charset=utf-8")
            return
        if route == "/api/review":
            try:
                body = json.dumps(review_rows(), ensure_ascii=False).encode("utf-8")
            except (OSError, ValueError):
                self._send(500, b'{"error":"Unable to load development review data."}', "application/json; charset=utf-8")
                return
            self._send(200, body, "application/json; charset=utf-8")
            return
        self._send(404, b"Not found", "text/plain; charset=utf-8")

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/api/review/save":
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 4096:
                raise ValueError
            payload = json.loads(self.rfile.read(length))
            row_id, label = payload.get("id"), payload.get("label")
            rationale = payload.get("rationale", "")
            if not isinstance(row_id, str) or not isinstance(label, str) or not isinstance(rationale, str):
                raise ValueError
            if len(rationale) > 500:
                raise ValueError
            save_human_review(row_id, label, rationale)
        except (ValueError, json.JSONDecodeError):
            self._send(400, b'{"error":"Invalid human review update."}', "application/json; charset=utf-8")
            return
        except OSError:
            self._send(500, b'{"error":"Unable to save human review."}', "application/json; charset=utf-8")
            return
        self._send(200, b'{"saved":true}', "application/json; charset=utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local human review of AI-assisted V3 development annotations.")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), ReviewHandler)
    print(f"Local human-review interface: http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopping local human-review interface.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
