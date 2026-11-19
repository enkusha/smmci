# Live demo script (about 8 minutes)

The demo runs on the **live system** at **https://smmci.vercel.app**. The same system on
`localhost` is the fallback.

## The day before
- [ ] Log in once at https://smmci.vercel.app with the demo account.
- [ ] Remove any earlier demo source for the ENA video (Sources → delete), so it can be added fresh.
- [ ] `models/afroxlmr-smmci` exists on the Mac (fine-tuned model; if missing:
      `huggingface-cli download <hf-user>/smmci-afroxlmr-sentiment --local-dir models/afroxlmr-smmci`).
- [ ] The local fallback starts: `uvicorn app.main:app --port 5000` and `cd frontend && npm run dev`
      (AirPlay Receiver off frees port 5000).
- [ ] The backup demo video is on the laptop (recorded run of the steps below).

## 15 minutes before
- [ ] Internet works.
- [ ] Open **https://smmci.vercel.app/api/health** and wait for `"status":"ok","db":"connected"`.
      The free services sleep when idle; the first request can take up to a minute.
- [ ] Terminal: `sh deploy/run-worker-online.sh` — leave the window open (it analyses new comments
      and survives database pauses). Keep the Mac plugged in and awake.
- [ ] Browser: https://smmci.vercel.app, logged in, workspace open, zoom 125%.
- [ ] Settings → Alerts: negative threshold **40%** (the default).

## Steps
1. **Dashboard** – sentiment and language mix of 4,857 real comments.
2. **Sources → Add source** – paste `https://youtu.be/_ZiBrQBzIXI`
   (ENA, Addis Ababa house-rent study, 336 comments; tested with the final model: 225 negative = 67%).
3. **Progress bar** – validating → collecting → analysing % → done (about 2 minutes).
   While it runs: Comments page, filter by Romanized Amharic; explain aspects with
   `ድምፅሽ በጣም ቆንጆ ነው ግን ቪዲዮው ጥሩ አይደለም` (voice positive, video quality negative).
4. **Alerts** – “Negative sentiment spike: about 67% of analysed comments are negative”.
5. **Comments filtered to negative** and the **written summary** of the source.
6. If time allows (1 minute each):
   - **Sign-up page** (log out or private window): type `Ethiopia@2024` → *too common*; a long
     password of unrelated words → *Strong*; the Terms of Service / Privacy Policy checkbox.
   - **Sun/moon button** – switch to the dark theme.
   - **Profile → Active sessions** – sign out another device.
   - **Connect YouTube screen** for a new account – *Skip for now* (YouTube is optional).

## If something goes wrong
- **Site slow or "server took too long":** the services are waking up — wait 30 s and retry.
- **Progress stuck at "analysing 0%":** the worker is not running — start
  `sh deploy/run-worker-online.sh` (it picks up the queued run).
- **Online site down or no internet:** switch to the local system (http://localhost:3000).
  Without YouTube access: Settings → Alerts → set the negative threshold to **15%** → the
  Zemene Kasse news video (21.7% negative) and the comedy show (16.4%) raise alerts immediately.
  Explain: each organisation sets its own sensitivity. Set it back to 40% afterwards.
- **Second video:** `https://youtu.be/0P0dR-Qpdgs` (Al Jazeera, Ethiopia fuel crisis, 425 comments,
  57% negative, English).
- **Last resort:** play the recorded demo video.

## After the defense
- Delete the demo source; stop the worker (Ctrl+C).
