"""Local-only interface for independently annotating the V3 development set."""

from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


PROJECT_ROOT = Path(__file__).resolve().parents[3]
SMS_DIR = PROJECT_ROOT / "experiments" / "phase4" / "sms"
ANNOTATOR_FILES = {
    "1": SMS_DIR / "sheet_annotator_1_dev.csv",
    "2": SMS_DIR / "sheet_annotator_2_dev.csv",
}
LABELS = ("sadness", "joy", "love", "anger", "fear", "surprise", "neutral", "unclear")
GUIDELINES_PATH = Path(__file__).with_name("annotation_guidelines.md")
_CSV_LOCK = threading.Lock()


def read_annotations(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read one annotator's sheet, returning only its header and rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        columns = reader.fieldnames
        if columns is None or not {"id", "text", "label", "note"}.issubset(columns):
            raise ValueError("Annotation CSV has an unexpected schema.")
        rows = list(reader)
    if any(not row.get("id") for row in rows):
        raise ValueError("Annotation CSV contains a row without an ID.")
    return columns, rows


def public_rows(annotator: str) -> list[dict[str, str]]:
    """Return only the selected annotator's IDs, messages, and own labels."""
    path = ANNOTATOR_FILES[annotator]
    with _CSV_LOCK:
        _, rows = read_annotations(path)
        return [{"id": row["id"], "text": row["text"], "label": row["label"]} for row in rows]


def save_label(annotator: str, row_id: str, label: str) -> None:
    """Update one label while retaining the CSV schema and every other field."""
    if label not in LABELS:
        raise ValueError("Label is not an allowed annotation value.")

    path = ANNOTATOR_FILES[annotator]
    with _CSV_LOCK:
        columns, rows = read_annotations(path)
        matching_rows = [row for row in rows if row["id"] == row_id]
        if len(matching_rows) != 1:
            raise ValueError("Annotation ID was not found uniquely in the selected sheet.")
        matching_rows[0]["label"] = label

        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as csv_file:
                temporary_path = csv_file.name
                writer = csv.DictWriter(csv_file, fieldnames=columns, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
                csv_file.flush()
                os.fsync(csv_file.fileno())
            os.replace(temporary_path, path)
        finally:
            if temporary_path is not None and os.path.exists(temporary_path):
                os.unlink(temporary_path)


PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>EMOTIS V3 local annotation</title>
  <style>
    :root { color-scheme: light; font: 16px/1.5 system-ui, sans-serif; }
    body { margin: 0; background: #f4f6f8; color: #17202a; }
    main { max-width: 760px; margin: 2rem auto; padding: 0 1rem; }
    h1 { font-size: 1.6rem; margin-bottom: .25rem; }
    .subtle { color: #52616b; }
    .toolbar, .navigation { display: flex; align-items: center; gap: .75rem; flex-wrap: wrap; }
    .card { margin: 1rem 0; padding: 1.25rem; background: white; border: 1px solid #d5dce2; border-radius: 12px; }
    #message { min-height: 5rem; white-space: pre-wrap; overflow-wrap: anywhere; font-size: 1.2rem; }
    #labels { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: .6rem; }
    button, select { font: inherit; padding: .55rem .8rem; border: 1px solid #82909c; border-radius: 7px; background: white; color: inherit; }
    button { cursor: pointer; }
    button[aria-pressed="true"] { background: #183b56; color: white; border-color: #183b56; }
    button:disabled { opacity: .45; cursor: not-allowed; }
    #status { min-height: 1.5rem; color: #315b3a; }
    details { margin-top: 1.1rem; }
    progress { width: min(100%, 28rem); height: 1rem; }
  </style>
</head>
<body>
<main>
  <h1>EMOTIS V3 annotation</h1>
  <p class="subtle">Local development annotations. Only the selected annotator’s sheet is loaded.</p>
  <div class="toolbar">
    <label for="annotator">Annotator</label>
    <select id="annotator"><option value="1">Annotator 1</option><option value="2">Annotator 2</option></select>
    <strong id="progressText" aria-live="polite"></strong>
  </div>
  <progress id="progress" max="1" value="0" aria-label="Completed annotations"></progress>
  <section class="card" aria-live="polite">
    <p id="message"></p>
    <div id="labels" aria-label="Choose an emotion label"></div>
    <p id="status" role="status"></p>
    <div class="navigation">
      <button id="previous" type="button">Previous</button>
      <button id="next" type="button">Next</button>
    </div>
  </section>
  <details>
    <summary>Annotation guidance</summary>
    <p>Label the emotion the sender expresses in the whole message, not the emotion a reader might feel from its topic. Choose the clearest supported primary emotion. Use love for directed affection or attachment, and surprise only when unexpectedness or astonishment is expressed.</p>
    <p>Neutral means the message is understandable but has no clearly expressed emotion. Use unclear when meaning or the emotional choice cannot be supported reliably; do not guess. Do not use model predictions.</p>
    <p><a href="/guidelines" target="_blank" rel="noopener">Open the full V3 annotation guidelines</a></p>
  </details>
</main>
<script>
const labelNames = ["Sadness", "Joy", "Love", "Anger", "Fear", "Surprise", "Neutral", "unclear"];
const labelValues = ["sadness", "joy", "love", "anger", "fear", "surprise", "neutral", "unclear"];
const selector = document.getElementById("annotator");
const message = document.getElementById("message");
const labelBox = document.getElementById("labels");
const status = document.getElementById("status");
const progressText = document.getElementById("progressText");
const progress = document.getElementById("progress");
let rows = [];
let index = 0;

function render() {
  if (!rows.length) {
    message.textContent = "No development messages are available in this sheet.";
    labelBox.replaceChildren();
    progressText.textContent = "0/0 completed";
    progress.max = 1; progress.value = 0;
    document.getElementById("previous").disabled = true;
    document.getElementById("next").disabled = true;
    return;
  }
  const row = rows[index];
  message.textContent = row.text;
  labelBox.replaceChildren(...labelValues.map((value, i) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = labelNames[i];
    button.setAttribute("aria-pressed", String(row.label === value));
    button.addEventListener("click", () => choose(value));
    return button;
  }));
  const completed = rows.filter(item => item.label).length;
  progressText.textContent = `${completed}/${rows.length} completed · message ${index + 1}/${rows.length}`;
  progress.max = rows.length; progress.value = completed;
  document.getElementById("previous").disabled = index === 0;
  document.getElementById("next").disabled = index === rows.length - 1;
  status.textContent = row.label ? `Current label: ${row.label}` : "Not yet labeled";
}

async function loadSelected() {
  status.textContent = "Loading selected sheet…";
  const response = await fetch(`/api/annotator/${selector.value}`);
  if (!response.ok) throw new Error("Could not load the selected development sheet.");
  rows = await response.json();
  index = 0;
  render();
}

async function choose(label) {
  const row = rows[index];
  status.textContent = "Saving…";
  const response = await fetch(`/api/annotator/${selector.value}/save`, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({id: row.id, label})
  });
  if (!response.ok) { status.textContent = "Save failed. Please retry."; return; }
  row.label = label;
  render();
  status.textContent = `Saved: ${label}`;
}

selector.addEventListener("change", () => loadSelected().catch(() => { status.textContent = "Could not load the selected development sheet."; }));
document.getElementById("previous").addEventListener("click", () => { if (index > 0) { index--; render(); } });
document.getElementById("next").addEventListener("click", () => { if (index + 1 < rows.length) { index++; render(); } });
loadSelected().catch(() => { message.textContent = "Could not load the selected development sheet."; });
</script>
</body>
</html>"""


class AnnotationHandler(BaseHTTPRequestHandler):
    """Serve the UI and a minimal same-origin API on loopback."""

    def log_message(self, _format: str, *_args: object) -> None:
        # Avoid logging IDs or other request details.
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
        parts = route.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "annotator" and parts[2] in ANNOTATOR_FILES:
            try:
                body = json.dumps(public_rows(parts[2]), ensure_ascii=False).encode("utf-8")
            except (OSError, ValueError):
                self._send(500, b'{"error":"Unable to read selected sheet."}', "application/json; charset=utf-8")
                return
            self._send(200, body, "application/json; charset=utf-8")
            return
        self._send(404, b"Not found", "text/plain; charset=utf-8")

    def do_POST(self) -> None:
        parts = urlsplit(self.path).path.strip("/").split("/")
        if len(parts) != 4 or parts[:2] != ["api", "annotator"] or parts[2] not in ANNOTATOR_FILES or parts[3] != "save":
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length < 1 or content_length > 4096:
                raise ValueError
            payload = json.loads(self.rfile.read(content_length))
            row_id = payload.get("id")
            label = payload.get("label")
            if not isinstance(row_id, str) or not isinstance(label, str):
                raise ValueError
            save_label(parts[2], row_id, label)
        except (ValueError, json.JSONDecodeError):
            self._send(400, b'{"error":"Invalid annotation update."}', "application/json; charset=utf-8")
            return
        except OSError:
            self._send(500, b'{"error":"Unable to save selected sheet."}', "application/json; charset=utf-8")
            return
        self._send(200, b'{"saved":true}', "application/json; charset=utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local EMOTIS V3 development annotation interface.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--folder", type=Path, help="folder with sheet_annotator_1.csv and sheet_annotator_2.csv to use instead")
    args = parser.parse_args()
    if args.folder:
        ANNOTATOR_FILES.update({n: args.folder / f"sheet_annotator_{n}.csv" for n in ANNOTATOR_FILES})
    server = ThreadingHTTPServer(("127.0.0.1", args.port), AnnotationHandler)
    print(f"Local annotation interface: http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopping local annotation interface.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
