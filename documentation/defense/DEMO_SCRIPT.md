# Live demo script (about 8 minutes)

## The day before
- [ ] `models/afroxlmr-smmci` exists (fine-tuned model; rebuild: `python -m scripts.finetune_sentiment`)
- [ ] Backend and frontend start without errors; log in once
- [ ] Remove any earlier demo source for the ENA video (Sources → delete), so it can be added fresh

## 30 minutes before
- [ ] macOS: System Settings → General → AirDrop & Handoff → **AirPlay Receiver off** (frees port 5000)
- [ ] Internet works (YouTube API)
- [ ] Terminal 1 (backend): `source venv/bin/activate && uvicorn app.main:app --port 5000`
- [ ] Terminal 2 (frontend): `cd frontend && npm run dev`
- [ ] Browser: http://localhost:3000, logged in, workspace open, zoom 125%
- [ ] Settings → Alerts: negative threshold **40%** (the default)

## Steps
1. **Dashboard** – sentiment and language mix of 4,857 real comments.
2. **Sources → Add source** – paste `https://youtu.be/_ZiBrQBzIXI`
   (ENA, Addis Ababa house-rent study, 336 comments; tested 13 Nov 2026 with the final model: 225 negative = 67%).
3. **Progress bar** – validating → collecting → analysing % → done (about 2 minutes).
   While it runs: Comments page, filter by Romanized Amharic; explain aspects with
   `ድምፅሽ በጣም ቆንጆ ነው ግን ቪዲዮው ጥሩ አይደለም` (voice positive, video quality negative).
4. **Alerts** – “Negative sentiment spike: about 67% of analysed comments are negative”.
5. **Comments filtered to negative** and the **written summary** of the source.
6. Optional: Profile → Active sessions (sign out another device).

## If something goes wrong
- **No internet / YouTube error:** Settings → Alerts → set the negative threshold to **15%** → the
  Zemene Kasse news video (21.7% negative) and the comedy show (16.4%) raise alerts immediately. Explain: each organisation sets
  its own sensitivity. Set it back to 40% afterwards.
- **Second video:** `https://youtu.be/0P0dR-Qpdgs` (Al Jazeera, Ethiopia fuel crisis, 425 comments, 57% negative, English).
- **Backend down:** restart Terminal 1; the analysis worker resumes queued work.
