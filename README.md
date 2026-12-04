
## Upload form and queue (n8n)

n8n runs directly with Node on your laptop, no Docker (see `docs/adr/0003-n8n-without-docker.md`). It needs **Node 24**.

1. Start it: `./n8n/start.sh`, then open http://localhost:5678 and create your local n8n account the first time.
2. Import the flow: in n8n, **Workflows → Import from file →** `n8n/upload-form.json`. Then click **Publish**.
3. Open the form: http://localhost:5678/form/lesson-upload

Each upload becomes one folder in `queue/`, named by upload time (Budapest), plus your short name, e.g. `queue/2026-12-04_153108_family-hanzi/`. Alphabetical order is oldest first. A note you type is saved as `note.txt`. `queue/` and `done/` are not committed.

`start.sh` lets the flows read `QUEUE_DIR`, touch files only inside this repo, and use the Execute Command node, which n8n 2 hides by default.
