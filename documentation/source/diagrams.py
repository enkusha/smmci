"""Draws every figure for the SMMCI project document (original work, no third-party images)."""
import datetime as dt
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import FancyBboxPatch, Ellipse, Rectangle

OUT = os.path.join(os.path.dirname(__file__), "figs")
os.makedirs(OUT, exist_ok=True)

NAVY, BLUE, TEAL, ORANGE, GREY, RED, GREEN = "#1F3864", "#2E75B6", "#2A9D8F", "#E07B39", "#6B7280", "#C0392B", "#2E7D32"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})


def save(fig, name):
    # The Word document carries numbered captions, so single-panel figures drop their titles.
    if name != "results.png":
        for a in fig.axes:
            a.set_title("")
    fig.savefig(os.path.join(OUT, name), dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def box(ax, x, y, w, h, text, fc="#EAF1FB", ec=BLUE, fs=9, bold=False, tc="black", r=0.02):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0.005,rounding_size={r}",
                                fc=fc, ec=ec, lw=1.3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "normal", color=tc, wrap=True)


def arrow(ax, x1, y1, x2, y2, text=None, color="#333", fs=7.5, style="-|>", ls="-"):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle=style, color=color, lw=1.1, linestyle=ls))
    if text:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2, text, fontsize=fs, ha="center", va="bottom",
                color="#333", bbox=dict(fc="white", ec="none", pad=0.5))


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    return fig, ax


# ---------------------------------------------------------------- 1. Gantt chart
def gantt():
    tasks = [
        ("1.1 Orientation, team & title submission", "2026-07-10", "2026-07-18", NAVY),
        ("1.2 Proposal writing & submission", "2026-07-18", "2026-07-25", NAVY),
        ("2.1 Stakeholder & context analysis", "2026-07-26", "2026-08-08", BLUE),
        ("2.2 Requirements specification (SRS)", "2026-08-04", "2026-08-22", BLUE),
        ("3.1 Architecture & data design (SDS)", "2026-08-18", "2026-09-05", BLUE),
        ("4.1 Environment setup & YouTube ingestion", "2026-08-25", "2026-09-19", ORANGE),
        ("4.2 NLP pipeline integration (pretrained models)", "2026-09-10", "2026-10-17", ORANGE),
        ("4.3 Worker, alerts & dashboard", "2026-09-20", "2026-10-31", ORANGE),
        ("4.4 Amharic / Romanized Amharic improvements", "2026-10-20", "2026-11-07", ORANGE),
        ("4.5 Accounts, admin, video links & progress", "2026-11-01", "2026-11-14", ORANGE),
        ("5.1 Unit & integration testing (continuous)", "2026-09-01", "2026-11-14", TEAL),
        ("5.2 End-to-end & usability testing", "2026-11-05", "2026-11-21", TEAL),
        ("6.1 Final report & user manual", "2026-11-10", "2026-12-05", GREY),
        ("6.2 Demo & defense preparation", "2026-11-28", "2026-12-12", GREY),
    ]
    fig, ax = plt.subplots(figsize=(10, 5.2))
    for i, (name, s, e, c) in enumerate(tasks):
        s, e = dt.date.fromisoformat(s), dt.date.fromisoformat(e)
        ax.barh(i, (e - s).days, left=mdates.date2num(s), color=c, height=0.55)
    ax.set_yticks(range(len(tasks)))
    ax.set_yticklabels([t[0] for t in tasks], fontsize=8.5)
    ax.invert_yaxis()
    ax.xaxis_date()
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right", fontsize=8)
    for label, d, col in [("Proposal due", "2026-07-25", RED), ("Final submission", "2026-12-05", RED)]:
        x = mdates.date2num(dt.date.fromisoformat(d))
        ax.axvline(x, color=col, ls="--", lw=1)
        ax.text(x, -0.9, label, color=col, fontsize=8, ha="center")
    ax.grid(axis="x", alpha=0.3)
    ax.set_title("Project schedule, July – December 2026", fontsize=11, fontweight="bold")
    save(fig, "gantt.png")


# ---------------------------------------------------------------- 2. High-level architecture
def architecture():
    fig, ax = canvas(10, 6.2)
    # external actors and services sit level with the component they talk to, so arrows stay straight
    box(ax, 0.01, 0.83, 0.19, 0.11, "Analyst / brand\nmanager (browser)", "#FFF4E5", ORANGE)
    box(ax, 0.01, 0.36, 0.19, 0.11, "Hugging Face hub\n(pretrained model\nweights, first run)", "#FDECEA", RED, 8)
    box(ax, 0.80, 0.58, 0.19, 0.10, "E-mail service\n(Brevo API / SMTP)", "#FDECEA", RED, 8)
    box(ax, 0.80, 0.36, 0.19, 0.11, "YouTube Data API v3\n+ Google OAuth 2.0", "#FDECEA", RED, 8)
    box(ax, 0.26, 0.83, 0.48, 0.11, "Presentation layer — Next.js web dashboard (HTTPS)\nDashboard · Sources · Comments · Analytics · Alerts · Admin", "#E8F5E9", GREEN, 8.5)
    ax.add_patch(Rectangle((0.24, 0.30), 0.52, 0.45, fc="#F7F9FC", ec=NAVY, lw=1.2, ls="--"))
    ax.text(0.25, 0.725, "Application layer — FastAPI backend (behind reverse proxy)", fontsize=8.5, fontweight="bold", color=NAVY)
    box(ax, 0.26, 0.58, 0.15, 0.10, "Auth, accounts\n& admin", fs=8)
    box(ax, 0.43, 0.58, 0.14, 0.10, "Workspaces,\nsources, aspects", fs=8)
    box(ax, 0.59, 0.58, 0.15, 0.10, "Analytics, alerts\n& summaries API", fs=8)
    box(ax, 0.26, 0.33, 0.23, 0.17, "Analysis worker\n(separate process)\nlanguage · spam · sentiment\naspects · topics · alerts", "#E6F4F1", TEAL, 8)
    box(ax, 0.51, 0.33, 0.23, 0.17, "Ingestion pipeline\n(videos, comments,\nretry, cursors)\n+ APScheduler", fs=8)
    box(ax, 0.30, 0.06, 0.40, 0.13, "Data layer — PostgreSQL 17\nusers · workspaces · sources · posts · youtube_comments\naspect scores · summaries · alerts · worker runs", "#EDE7F6", "#5E35B1", 8)
    arrow(ax, 0.20, 0.885, 0.26, 0.885)
    arrow(ax, 0.50, 0.83, 0.50, 0.75, "REST / JSON (via /api proxy)")
    arrow(ax, 0.80, 0.415, 0.74, 0.415, "HTTPS", color=RED)
    arrow(ax, 0.20, 0.415, 0.26, 0.415, "", color=RED)
    arrow(ax, 0.74, 0.63, 0.80, 0.63, "", color=RED)
    arrow(ax, 0.375, 0.33, 0.42, 0.19, "read / write")
    arrow(ax, 0.625, 0.33, 0.58, 0.19, "store")
    ax.set_title("Figure: High-level architecture of the SMMCI system", fontsize=10, fontweight="bold")
    save(fig, "architecture.png")


# ---------------------------------------------------------------- 3. Analysis pipeline flow
def pipeline():
    fig, ax = canvas(10, 4.4)
    steps = [
        ("YouTube\ncomment", "#FFF4E5", ORANGE),
        ("Clean &\nnormalise", "#EAF1FB", BLUE),
        ("Language\ndetection", "#EAF1FB", BLUE),
        ("Spam\ncheck", "#EAF1FB", BLUE),
        ("Sentiment\nmodel routing", "#E6F4F1", TEAL),
        ("Aspect\nmatching", "#E6F4F1", TEAL),
        ("Topic\nclustering", "#E6F4F1", TEAL),
        ("Store &\naggregate", "#EDE7F6", "#5E35B1"),
        ("Alerts &\ndashboard", "#FDECEA", RED),
    ]
    w, gap, y = 0.095, 0.014, 0.62
    for i, (t, fc, ec) in enumerate(steps):
        x = 0.01 + i * (w + gap)
        box(ax, x, y, w, 0.2, t, fc, ec, 8)
        if i:
            arrow(ax, x - gap, y + 0.1, x, y + 0.1)
    # routing detail
    box(ax, 0.30, 0.06, 0.20, 0.36, "Language routing\n\nGe'ez script (am)\nRomanized Amharic (am-latn)\n→ AfroXLMR-AfriSenti\n\nEnglish / other\n→ Twitter-RoBERTa", "#F1F8E9", GREEN, 8)
    box(ax, 0.54, 0.06, 0.20, 0.36, "Outputs per comment\n\nlanguage · is_spam\nsentiment label, score,\nconfidence\naspect scores · topics", "#F7F9FC", NAVY, 8)
    box(ax, 0.78, 0.06, 0.21, 0.36, "Alert rules (per workspace)\n\nnegative % > 40\naverage score < −0.35\nspam % > 25\nmin. 10 comments", "#FDECEA", RED, 8)
    arrow(ax, 0.48, 0.62, 0.42, 0.42, ls="--")
    arrow(ax, 0.86, 0.62, 0.88, 0.42, ls="--")
    ax.set_title("Figure: Comment analysis pipeline", fontsize=10, fontweight="bold")
    save(fig, "pipeline.png")


# ---------------------------------------------------------------- 4. Use case diagram
def actor(ax, x, y, name):
    ax.add_patch(plt.Circle((x, y + 0.075), 0.018, fill=False, lw=1.3))
    ax.plot([x, x], [y + 0.057, y + 0.0], color="k", lw=1.3)
    ax.plot([x - 0.025, x + 0.025], [y + 0.035, y + 0.035], color="k", lw=1.3)
    ax.plot([x, x - 0.022], [y, y - 0.04], color="k", lw=1.3)
    ax.plot([x, x + 0.022], [y, y - 0.04], color="k", lw=1.3)
    ax.text(x, y - 0.065, name, ha="center", va="top", fontsize=8.5)


def usecase(ax, x, y, text, w=0.25, h=0.07):
    ax.add_patch(Ellipse((x, y), w, h, fc="#EAF1FB", ec=BLUE, lw=1.2))
    ax.text(x, y, text, ha="center", va="center", fontsize=7.8)


def usecases():
    fig, ax = canvas(10, 7.5)
    ax.add_patch(Rectangle((0.18, 0.02), 0.64, 0.95, fill=False, ec=NAVY, lw=1.3))
    ax.text(0.5, 0.945, "Social Media Monitoring and Comment Intelligence System", ha="center", fontsize=9, fontweight="bold", color=NAVY)
    left = [("UC1 Register / log in", 0.86), ("UC2 Connect YouTube account", 0.77), ("UC3 Manage workspace", 0.68),
            ("UC4 Add & configure source", 0.59), ("UC5 Run ingestion", 0.50), ("UC6 Run / reset analysis", 0.41)]
    right = [("UC7 View dashboard", 0.86), ("UC8 Browse & filter comments", 0.77), ("UC9 View analytics & aspects", 0.68),
             ("UC10 Manage brand aliases & aspects", 0.59), ("UC11 Review alerts", 0.50), ("UC12 Generate summary", 0.41)]
    for t, y in left:
        usecase(ax, 0.36, y, t)
    for t, y in right:
        usecase(ax, 0.64, y, t, 0.30)
    usecase(ax, 0.335, 0.30, "UC14 Administer accounts\n& system health", 0.245)
    usecase(ax, 0.68, 0.30, "UC13 Verify e-mail /\nreset password", 0.22)
    usecase(ax, 0.36, 0.20, "Scheduled ingestion", 0.22)
    usecase(ax, 0.64, 0.20, "Analyse comments & raise alerts", 0.27)
    actor(ax, 0.08, 0.66, "Workspace\nowner / editor\n(inherits all\nViewer use cases)")
    actor(ax, 0.92, 0.66, "Viewer")
    actor(ax, 0.08, 0.40, "Platform\nadmin")
    actor(ax, 0.08, 0.17, "Scheduler")
    actor(ax, 0.92, 0.17, "Analysis worker")
    for _, y in left:
        ax.plot([0.11, 0.235], [0.69, y], color=GREY, lw=0.7)
    for _, y in right[:3] + right[4:5]:
        ax.plot([0.89, 0.765], [0.69, y], color=GREY, lw=0.7)
    ax.plot([0.105, 0.212], [0.43, 0.30], color=GREY, lw=0.8)
    ax.plot([0.89, 0.79], [0.69, 0.31], color=GREY, lw=0.7)
    ax.plot([0.11, 0.25], [0.2, 0.2], color=GREY, lw=0.8)
    ax.plot([0.89, 0.775], [0.2, 0.2], color=GREY, lw=0.8)
    ax.annotate("", xy=(0.58, 0.232), xytext=(0.44, 0.385),
                arrowprops=dict(arrowstyle="-|>", ls="--", color=GREY))
    ax.text(0.475, 0.355, "«include»", fontsize=7, color=GREY)
    ax.set_title("Figure: Use case diagram", fontsize=10, fontweight="bold")
    save(fig, "usecase.png")


# ---------------------------------------------------------------- 5. Activity diagram
def activity():
    fig, ax = canvas(8.5, 9)
    def act(y, t, x=0.5, w=0.42):
        box(ax, x - w / 2, y, w, 0.055, t, "#EAF1FB", BLUE, 8.5, r=0.03)
    ax.add_patch(plt.Circle((0.5, 0.965), 0.013, color="k"))
    seq = [(0.88, "Log in"), (0.80, "Connect YouTube account (OAuth)"), (0.72, "Create workspace, brand aliases, aspects"),
           (0.64, "Add YouTube channel or video link"), (0.56, "Run ingestion (videos → comments)")]
    prev = 0.952
    for y, t in seq:
        arrow(ax, 0.5, prev, 0.5, y + 0.055)
        act(y, t)
        prev = y
    # decision
    ax.add_patch(plt.Polygon([[0.5, 0.515], [0.58, 0.48], [0.5, 0.445], [0.42, 0.48]], fc="#FFF4E5", ec=ORANGE))
    arrow(ax, 0.5, 0.56, 0.5, 0.515)
    ax.text(0.5, 0.48, "Brand filter\non?", ha="center", va="center", fontsize=7)
    act(0.36, "Analyse every comment", 0.27, 0.36)
    act(0.36, "Analyse brand-mentioning\ncomments only", 0.73, 0.36)
    arrow(ax, 0.42, 0.48, 0.27, 0.415, "no")
    arrow(ax, 0.58, 0.48, 0.73, 0.415, "yes")
    act(0.26, "Language → spam → sentiment → aspects → topics", 0.5, 0.62)
    arrow(ax, 0.27, 0.36, 0.42, 0.315)
    arrow(ax, 0.73, 0.36, 0.58, 0.315)
    act(0.17, "Aggregate, evaluate alert thresholds")
    arrow(ax, 0.5, 0.26, 0.5, 0.225)
    act(0.08, "View dashboard, comments, analytics, alerts")
    arrow(ax, 0.5, 0.17, 0.5, 0.135)
    arrow(ax, 0.5, 0.08, 0.5, 0.035)
    ax.add_patch(plt.Circle((0.5, 0.02), 0.014, fc="white", ec="k", lw=1.5))
    ax.add_patch(plt.Circle((0.5, 0.02), 0.008, color="k"))
    ax.set_title("Figure: Activity diagram — from login to insight", fontsize=10, fontweight="bold")
    save(fig, "activity.png")


# ---------------------------------------------------------------- 6. ER diagram
def entity(ax, x, y, name, fields, w=0.2):
    h = 0.035 * (len(fields) + 1)
    ax.add_patch(Rectangle((x, y - h), w, h, fc="white", ec=NAVY, lw=1.2))
    ax.add_patch(Rectangle((x, y - 0.035), w, 0.035, fc=NAVY, ec=NAVY))
    ax.text(x + w / 2, y - 0.0175, name, ha="center", va="center", color="white", fontsize=8, fontweight="bold")
    for i, f in enumerate(fields):
        ax.text(x + 0.008, y - 0.035 * (i + 1.5), f, va="center", fontsize=6.8)
    return (x, y, w, h)


def er():
    fig, ax = canvas(11, 8.4)
    c = [0.01, 0.26, 0.51, 0.76]
    entity(ax, c[0], 0.97, "users", ["PK id", "email", "display_name", "is_verified, is_active", "is_admin"], 0.22)
    entity(ax, c[0], 0.72, "social_accounts", ["PK id", "FK user_id", "platform_user_id", "access / refresh token"], 0.22)
    entity(ax, c[0], 0.47, "workspace_brand_aliases", ["PK id", "FK workspace_id", "alias"], 0.22)
    entity(ax, c[0], 0.24, "alerts", ["PK id", "FK workspace_id", "FK source_id", "severity, status"], 0.22)
    entity(ax, c[1], 0.97, "workspace_members", ["FK workspace_id", "FK user_id", "role (owner/editor/viewer)"], 0.22)
    entity(ax, c[1], 0.72, "workspaces", ["PK id", "FK owner_id", "name", "FK primary_social_account_id"], 0.22)
    entity(ax, c[1], 0.45, "aspects", ["PK id", "FK workspace_id", "name, is_active"], 0.22)
    entity(ax, c[1], 0.22, "workspace_alert_settings", ["FK workspace_id", "negative %, spam %", "min. comments"], 0.22)
    entity(ax, c[2], 0.97, "sources", ["PK id", "FK workspace_id", "source_type (channel/video)", "channel / video id", "status, run_state"], 0.22)
    entity(ax, c[2], 0.70, "posts", ["PK id", "FK source_id", "platform_post_id", "title, thumbnail_url"], 0.22)
    entity(ax, c[2], 0.45, "comment_aspect_scores", ["FK comment_id", "FK aspect_id", "sentiment, confidence"], 0.22)
    entity(ax, c[2], 0.22, "analysis_worker_runs", ["PK id", "FK workspace_id", "status", "processed_count"], 0.22)
    entity(ax, c[3], 0.97, "analysis_jobs", ["PK id", "FK source_id", "target_id (video)", "aggregate counts"], 0.22)
    entity(ax, c[3], 0.72, "youtube_comments", ["PK id", "FK job_id", "text_original / cleaned", "detected_language",
                                                "is_spam, spam_score", "sentiment label / score", "topics"], 0.22)
    entity(ax, c[3], 0.36, "aspect_summaries", ["FK source_id", "FK aspect_id", "pos / neu / neg counts"], 0.22)
    entity(ax, c[3], 0.17, "admin_audit_log", ["PK id, FK admin_id → users", "action, target_email", "created_at"], 0.22)

    def link(pts, label="", lp=None):
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=GREY, lw=0.9)
        if label and label != "1 : N":  # caption states: unlabelled links are one-to-many
            x, y = lp or ((xs[0] + xs[1]) / 2, (ys[0] + ys[1]) / 2)
            ax.text(x, y, label, fontsize=6.5, color=NAVY, ha="center", va="center",
                    bbox=dict(fc="white", ec="none", pad=0.3))
    link([(0.12, 0.76), (0.12, 0.72)], "1 : N")
    link([(0.23, 0.90), (0.26, 0.90)], "1 : N")
    link([(0.23, 0.82), (0.26, 0.68)], "owns", (0.245, 0.75))
    link([(0.37, 0.83), (0.37, 0.72)], "1 : N")
    link([(0.26, 0.62), (0.23, 0.62)], "brand", (0.245, 0.645))
    link([(0.26, 0.58), (0.245, 0.58), (0.245, 0.40), (0.23, 0.40)], "1 : N", (0.245, 0.49))
    link([(0.26, 0.56), (0.25, 0.56), (0.25, 0.17), (0.23, 0.17)], "1 : N", (0.25, 0.28))
    link([(0.37, 0.545), (0.37, 0.45)], "1 : N")
    link([(0.48, 0.60), (0.495, 0.60), (0.495, 0.85), (0.51, 0.85)], "1 : N", (0.495, 0.72))
    link([(0.48, 0.565), (0.50, 0.565), (0.50, 0.15), (0.51, 0.15)], "1 : N", (0.50, 0.40))
    link([(0.48, 0.555), (0.488, 0.555), (0.488, 0.15), (0.48, 0.15)], "1 : 1", (0.488, 0.27))
    link([(0.62, 0.76), (0.62, 0.70)], "1 : N")
    link([(0.73, 0.90), (0.76, 0.90)], "1 : N")
    link([(0.87, 0.795), (0.87, 0.72)], "1 : N")
    link([(0.48, 0.40), (0.51, 0.40)], "1 : N")
    link([(0.80, 0.44), (0.80, 0.39), (0.73, 0.39)], "1 : N", (0.80, 0.415))
    link([(0.73, 0.80), (0.745, 0.80), (0.745, 0.30), (0.76, 0.30)], "1 : N", (0.745, 0.62))
    link([(0.37, 0.31), (0.37, 0.285), (0.74, 0.285), (0.74, 0.27), (0.76, 0.27)], "1 : N", (0.62, 0.285))
    save(fig, "er.png")


# ---------------------------------------------------------------- 7. Class diagram
def cls(ax, x, y, name, attrs, ops, w=0.23):
    lines = len(attrs) + len(ops)
    h = 0.032 * (lines + 1) + 0.01
    ax.add_patch(Rectangle((x, y - h), w, h, fc="white", ec=NAVY, lw=1.2))
    ax.add_patch(Rectangle((x, y - 0.032), w, 0.032, fc="#DCE6F4", ec=NAVY))
    ax.text(x + w / 2, y - 0.016, name, ha="center", va="center", fontsize=8, fontweight="bold")
    yy = y - 0.048
    for a in attrs:
        ax.text(x + 0.006, yy, a, fontsize=6.6, va="center")
        yy -= 0.032
    ax.plot([x, x + w], [yy + 0.016, yy + 0.016], color=NAVY, lw=0.8)
    for o in ops:
        ax.text(x + 0.006, yy - 0.002, o, fontsize=6.6, va="center")
        yy -= 0.032
    return h


def classes():
    fig, ax = canvas(11, 7.8)
    cls(ax, 0.01, 0.97, "AnalysisWorkerManager", ["- process: subprocess"], ["+ start()", "+ stop()", "- monitor()"], 0.22)
    cls(ax, 0.27, 0.97, "AnalysisWorker (module)", ["- batch_size: int", "- require_brand_mention: bool"],
        ["+ process_batch()", "+ claim_worker_run()", "+ refresh_aspect_summaries()", "+ generate_source_alerts()"], 0.22)
    cls(ax, 0.53, 0.97, "TextProcessingPipeline", ["- sentiment_analyzer", "- spam_detector"],
        ["+ process_comment()", "+ process_and_cluster_batch()"], 0.22)
    cls(ax, 0.78, 0.97, "BuiltinSummary (module)", ["MIN_COMMENTS = 5"], ["+ collect_source_stats()", "+ build_summary()"], 0.21)
    cls(ax, 0.01, 0.52, "AlertRepository (module)", [], ["+ create_alert_if_not_open()", "+ resolve_open_alerts...()",
                                                          "+ acknowledge_alert()", "+ resolve_alert()"], 0.22)
    cls(ax, 0.27, 0.52, "SpamDetector", ["- spam_keywords: list"], ["+ detect_spam()"], 0.22)
    cls(ax, 0.53, 0.52, "SentimentAnalyzer", ["- english_model: RoBERTa", "- amharic_model: AfroXLMR"],
        ["+ analyze_batch()", "- should_use_amharic_model()", "- detect_aspects_for_one()"], 0.22)
    cls(ax, 0.78, 0.52, "TopicClusterer", ["- vectorizer: TF-IDF", "- model: KMeans"],
        ["+ cluster()", "+ extract_top_words..()"], 0.21)
    cls(ax, 0.01, 0.21, "IngestionPipeline (module)", ["- config: Video/CommentConfig"],
        ["+ run_post_ingestion()", "+ run_comment_ingestion()"], 0.22)
    cls(ax, 0.27, 0.21, "YouTubeClient", ["- api_key: str", "- quota: QuotaTracker"],
        ["+ get_channel_videos()", "+ get_comment_threads()"], 0.22)
    cls(ax, 0.53, 0.21, "LanguageDetection (module)", ["ROMANIZED_AMHARIC_WORDS"],
        ["+ detect_language()", "+ is_romanized_amharic()", "+ is_amharic_script()"], 0.22)
    cls(ax, 0.78, 0.21, "SourceResolver (module)", [],
        ["+ resolve_channel_url()", "+ extract_video_id()", "+ resolve_video_url()"], 0.21)
    arrow(ax, 0.23, 0.90, 0.27, 0.90, "spawns", color=GREY, fs=6.5)
    arrow(ax, 0.49, 0.90, 0.53, 0.90, "uses", color=GREY, fs=6.5)
    arrow(ax, 0.33, 0.73, 0.15, 0.52, "calls", color=GREY, fs=6.5)
    arrow(ax, 0.60, 0.80, 0.42, 0.52, "has", color=GREY, fs=6.5)
    arrow(ax, 0.64, 0.80, 0.64, 0.52, "has", color=GREY, fs=6.5)
    arrow(ax, 0.68, 0.80, 0.86, 0.52, "creates", color=GREY, fs=6.5)
    arrow(ax, 0.64, 0.32, 0.64, 0.21, "uses", color=GREY, fs=6.5)
    arrow(ax, 0.23, 0.14, 0.27, 0.14, "uses", color=GREY, fs=6.5)
    save(fig, "class.png")


# ---------------------------------------------------------------- 8. Sequence diagrams
def sequence(name, title, parts, msgs, h=6):
    fig, ax = canvas(10, h)
    n = len(parts)
    xs = [0.09 + i * (0.82 / (n - 1)) for i in range(n)]
    for x, p in zip(xs, parts):
        box(ax, x - 0.07, 0.90, 0.14, 0.07, p, "#EAF1FB", BLUE, 7.8)
        ax.plot([x, x], [0.03, 0.90], color=GREY, ls="--", lw=0.8)
    step = 0.82 / (len(msgs) + 1)
    for i, (a, b, t, ret) in enumerate(msgs):
        y = 0.86 - (i + 1) * step
        if a == b:
            ax.annotate("", xy=(xs[a] + 0.005, y - 0.025), xytext=(xs[a] + 0.005, y),
                        arrowprops=dict(arrowstyle="-|>", connectionstyle="arc3,rad=-1.4", color="#333", lw=0.9))
            ax.text(xs[a] + 0.04, y - 0.012, f"{i + 1}. {t}", fontsize=7, va="center")
            continue
        arrow(ax, xs[a], y, xs[b], y, color="#888" if ret else "#333", ls="--" if ret else "-")
        ax.text((xs[a] + xs[b]) / 2, y + 0.008, f"{i + 1}. {t}", fontsize=7, ha="center", va="bottom")
    ax.set_title(title, fontsize=10, fontweight="bold")
    save(fig, name)


def sequences():
    sequence("seq_login.png", "Figure: Sequence diagram — login and YouTube connection",
             ["User", "Next.js\nfrontend", "FastAPI\n/auth", "PostgreSQL", "Google\nOAuth"],
             [(0, 1, "enter email & password", 0), (1, 2, "POST /auth/login", 0), (2, 3, "fetch user & bcrypt hash", 0),
              (3, 2, "user row", 1), (2, 2, "verify password, set session cookie", 0), (2, 1, "200 OK + user", 1),
              (0, 1, "click Connect YouTube", 0), (1, 2, "GET connect-url", 0), (2, 4, "redirect with state", 0),
              (4, 2, "callback with code", 1), (2, 3, "store channel & tokens", 0), (2, 1, "redirect to /settings", 1)], 6.5)
    sequence("seq_reset.png", "Figure: Sequence diagram — password reset",
             ["User", "Next.js\nfrontend", "FastAPI\n/auth", "PostgreSQL", "SMTP\n(Gmail)"],
             [(0, 1, "Forgot password? enter e-mail", 0), (1, 2, "POST /auth/forgot-password", 0), (2, 3, "create one-time token (1 h)", 0),
              (2, 4, "send reset link", 0), (2, 1, "same reply for any e-mail", 1), (0, 1, "open link, enter new password", 0),
              (1, 2, "POST /auth/reset-password", 0), (2, 3, "consume token, store new bcrypt hash", 0),
              (2, 2, "password version changes", 0), (2, 1, "200 OK — sign in again", 1), (2, 3, "older sessions rejected (401)", 0)], 6.2)
    sequence("seq_ingest.png", "Figure: Sequence diagram — source ingestion",
             ["User", "FastAPI\n/workspaces", "Ingestion\npipeline", "YouTube\nData API", "PostgreSQL"],
             [(0, 1, "Run now (POST .../ingest)", 0), (1, 2, "background task", 0), (2, 3, "search.list (videos)", 0),
              (3, 2, "video ids", 1), (2, 3, "videos.list (details)", 0), (2, 4, "upsert posts, save cursor", 0),
              (2, 3, "commentThreads.list (pages)", 0), (3, 2, "comments + replies", 1), (2, 2, "normalise, deduplicate", 0),
              (2, 4, "bulk insert comments", 0), (2, 4, "queue analysis run", 0)], 6.2)
    sequence("seq_analysis.png", "Figure: Sequence diagram — analysis and alert generation",
             ["Analysis\nworker", "PostgreSQL", "Text processing\npipeline", "Sentiment\nmodels", "Alert\nrepository"],
             [(0, 1, "claim queued run (SKIP LOCKED)", 0), (0, 1, "fetch pending comments", 0), (0, 2, "process batch", 0),
              (2, 2, "clean, detect language, spam", 0), (2, 3, "classify (AfroXLMR / RoBERTa)", 0), (3, 2, "label + confidence", 1),
              (2, 0, "results + topics", 1), (0, 1, "update comments & aspect scores", 0), (0, 1, "refresh summaries", 0),
              (0, 4, "evaluate thresholds", 0), (4, 1, "create / resolve alerts", 0), (0, 1, "mark run completed", 0)], 6.5)


# ---------------------------------------------------------------- 9. State charts
def states(name, title, nodes, edges, size=(9, 3.6)):
    fig, ax = canvas(*size)
    pos = {}
    for k, (x, y, t) in nodes.items():
        box(ax, x - 0.08, y - 0.07, 0.16, 0.14, t, "#EAF1FB", BLUE, 8, r=0.04)
        pos[k] = (x, y)
    for edge in edges:
        a, b, t = edge[:3]
        (x1, y1), (x2, y2) = pos[a], pos[b]
        dx = 0.08 if x2 > x1 else -0.08 if x2 < x1 else 0
        dy = 0.07 if y2 > y1 else -0.07 if y2 < y1 else 0
        if len(edge) == 4:  # explicit label position, keeps labels off other lines
            arrow(ax, x1 + dx, y1 + (dy if dx == 0 else 0), x2 - dx, y2 - (dy if dx == 0 else 0), fs=7)
            ax.text(*edge[3], t, fontsize=7, ha="left", va="center", color="#333")
        else:
            arrow(ax, x1 + dx, y1 + (dy if dx == 0 else 0), x2 - dx, y2 - (dy if dx == 0 else 0), t, fs=7)
    ax.set_title(title, fontsize=10, fontweight="bold")
    save(fig, name)


def statecharts():
    states("state_alert.png", "Figure: State chart — alert lifecycle",
           {"o": (0.1, 0.5, "Threshold\ncrossed"), "n": (0.37, 0.5, "New"), "a": (0.64, 0.75, "Acknowledged"), "r": (0.9, 0.5, "Resolved")},
           [("o", "n", "create"), ("n", "a", "user acknowledges"), ("a", "r", "user resolves"), ("n", "r", "condition healthy\n(auto-resolve)")])
    states("state_comment.png", "Figure: State chart — comment processing lifecycle",
           {"i": (0.1, 0.5, "Ingested\n(raw)"), "q": (0.34, 0.5, "Pending\nanalysis"), "a": (0.6, 0.75, "Analysed"),
            "s": (0.6, 0.25, "Skipped\n(brand filter on)"), "g": (0.88, 0.5, "Aggregated\n& visible")},
           [("i", "q", "stored"), ("q", "a", "worker run"), ("q", "s", "no brand mention"), ("a", "g", "rollup"),
            ("s", "g", "neutral")])
    states("state_source.png", "Figure: State chart — source lifecycle",
           {"p": (0.10, 0.5, "Pending\nvalidation"), "a": (0.37, 0.5, "Active\n(up to date)"), "e": (0.64, 0.15, "Error /\nrun failed"),
            "c": (0.64, 0.82, "Collecting"), "n": (0.90, 0.5, "Analysing\n(0–100 %)")},
           [("p", "a", "channel or video\nlink resolved"), ("p", "e", "resolve fails"), ("a", "c", "Run now /\nscheduler"),
            ("c", "n", "comments stored"), ("n", "a", "all analysed"), ("c", "e", "run fails", (0.655, 0.33))], size=(9, 4.2))


# ---------------------------------------------------------------- 10. Deployment diagram
def deployment():
    fig, ax = canvas(10, 6.0)
    def node(x, y, w, h, t):
        ax.add_patch(Rectangle((x, y), w, h, fc="#F7F9FC", ec=NAVY, lw=1.3))
        ax.add_patch(plt.Polygon([[x, y + h], [x + 0.015, y + h + 0.035], [x + w + 0.015, y + h + 0.035], [x + w, y + h]], fc="#DCE6F4", ec=NAVY))
        ax.add_patch(plt.Polygon([[x + w, y], [x + w + 0.015, y + 0.035], [x + w + 0.015, y + h + 0.035], [x + w, y + h]], fc="#DCE6F4", ec=NAVY))
        ax.text(x + 0.008, y + h - 0.012, t, fontsize=8, fontweight="bold", color=NAVY, va="top")
    def path(points, label=None, lp=None):
        xs, ys = zip(*points)
        ax.plot(xs[:-1], ys[:-1], color="#555", lw=1.1, ls="--")
        arrow(ax, xs[-2], ys[-2], xs[-1], ys[-1], ls="--", color="#555")
        if label:
            ax.text(lp[0], lp[1], label, fontsize=7.5, ha="center", va="bottom", color="#333", bbox=dict(fc="white", ec="none", pad=0.5))
    node(0.01, 0.50, 0.16, 0.26, "«device»\nUser computer\nor phone")
    box(ax, 0.025, 0.53, 0.13, 0.09, "Web browser", fs=8)
    node(0.23, 0.50, 0.19, 0.26, "«cloud» Vercel")
    box(ax, 0.24, 0.53, 0.17, 0.12, "Next.js website\n(/api forwarded\nto the API)", "#E8F5E9", GREEN, 7.5)
    node(0.48, 0.50, 0.21, 0.26, "«cloud» Render")
    box(ax, 0.49, 0.53, 0.19, 0.12, "FastAPI + Uvicorn\n(migrations at start)", fs=7.5)
    node(0.48, 0.09, 0.21, 0.24, "«cloud» Neon")
    box(ax, 0.49, 0.12, 0.19, 0.11, "PostgreSQL 17\n(managed, TLS)", "#EDE7F6", "#5E35B1", 7.5)
    node(0.13, 0.09, 0.29, 0.28, "«device» Analysis worker host\n(team computer, GPU/MPS)")
    box(ax, 0.145, 0.12, 0.115, 0.12, "Fine-tuned\nmodel\n(local copy)", "#FFF4E5", ORANGE, 7.5)
    box(ax, 0.295, 0.12, 0.11, 0.12, "Analysis\nworker\n(PyTorch)", "#E6F4F1", TEAL, 7.5)
    node(0.76, 0.09, 0.22, 0.69, "«cloud»\nExternal services")
    box(ax, 0.775, 0.57, 0.19, 0.09, "GitHub (private\nrepository)", "#F7F9FC", GREY, 7.5)
    box(ax, 0.775, 0.43, 0.19, 0.09, "YouTube Data API v3\n+ Google OAuth", "#FDECEA", RED, 7.5)
    box(ax, 0.775, 0.29, 0.19, 0.09, "Brevo e-mail API", "#FDECEA", RED, 7.5)
    box(ax, 0.775, 0.12, 0.19, 0.10, "Hugging Face Hub\n(private model copy)", "#FDECEA", RED, 7.5)
    arrow(ax, 0.155, 0.575, 0.24, 0.59, "HTTPS")
    arrow(ax, 0.41, 0.59, 0.49, 0.59, "HTTPS")
    arrow(ax, 0.585, 0.53, 0.585, 0.23, "SQL / TLS")
    arrow(ax, 0.26, 0.18, 0.295, 0.18)
    arrow(ax, 0.405, 0.175, 0.49, 0.175, "SQL / TLS")
    arrow(ax, 0.68, 0.585, 0.775, 0.475, "HTTPS")
    arrow(ax, 0.68, 0.545, 0.775, 0.335, "HTTPS")
    # GitHub -> automatic deployment of website and API (routed above the nodes)
    path([(0.955, 0.66), (0.955, 0.90), (0.325, 0.90), (0.325, 0.795)], "push → automatic deploy", (0.64, 0.90))
    arrow(ax, 0.585, 0.90, 0.585, 0.795, ls="--", color="#555")
    # Hugging Face -> model download (routed below the nodes)
    path([(0.87, 0.12), (0.87, 0.03), (0.2, 0.03), (0.2, 0.12)], "model download", (0.53, 0.03))
    save(fig, "deployment.png")


# ---------------------------------------------------------------- 11. Navigation map
def navigation():
    fig, ax = canvas(10, 4.6)
    box(ax, 0.02, 0.62, 0.13, 0.12, "Login /\nSign up", "#FFF4E5", ORANGE, 8)
    box(ax, 0.20, 0.62, 0.15, 0.12, "Connect YouTube\n(optional, Skip)", "#FFF4E5", ORANGE, 8)
    box(ax, 0.40, 0.62, 0.15, 0.12, "Create first\nworkspace", "#FFF4E5", ORANGE, 8)
    box(ax, 0.62, 0.55, 0.16, 0.26, "Dashboard\n(home)", "#E8F5E9", GREEN, 9, True)
    for i, t in enumerate(["Sources", "Comment\nIntelligence", "Analytics", "Alerts", "Settings"]):
        box(ax, 0.84, 0.86 - i * 0.18, 0.14, 0.12, t, fs=8)
        arrow(ax, 0.78, 0.68, 0.84, 0.92 - i * 0.18)
    box(ax, 0.40, 0.18, 0.18, 0.12, "Analysis monitor\n(/demo-monitor)", "#F7F9FC", GREY, 8)
    box(ax, 0.62, 0.18, 0.16, 0.12, "Profile\n(password, e-mail)", "#F7F9FC", GREY, 8)
    box(ax, 0.02, 0.30, 0.13, 0.12, "Forgot / reset\npassword", "#FFF4E5", ORANGE, 8)
    box(ax, 0.02, 0.86, 0.13, 0.11, "Privacy Policy /\nTerms (public)", "#F7F9FC", GREY, 7.5)
    arrow(ax, 0.085, 0.74, 0.085, 0.86)
    box(ax, 0.19, 0.18, 0.16, 0.12, "Admin dashboard\n(admins only)", "#FDECEA", RED, 8)
    arrow(ax, 0.085, 0.62, 0.085, 0.42)
    arrow(ax, 0.63, 0.57, 0.35, 0.27)
    arrow(ax, 0.15, 0.68, 0.20, 0.68)
    arrow(ax, 0.35, 0.68, 0.40, 0.68)
    arrow(ax, 0.55, 0.68, 0.62, 0.68)
    arrow(ax, 0.66, 0.55, 0.52, 0.30)
    arrow(ax, 0.70, 0.55, 0.70, 0.30)
    ax.set_title("Figure: User interface navigation map", fontsize=10, fontweight="bold")
    save(fig, "navigation.png")


# ---------------------------------------------------------------- 12. Result charts (real data from 71-comment run)
def results():
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6))
    runs = ["Run 1\noriginal", "Run 2\nfilter off", "Run 3\nfixed"]
    pos, neu, neg = [0, 16, 32], [71, 54, 34], [0, 1, 5]
    ax = axes[0]
    ax.bar(runs, pos, color=GREEN, label="positive")
    ax.bar(runs, neu, bottom=pos, color="#B0BEC5", label="neutral")
    ax.bar(runs, neg, bottom=[p + n for p, n in zip(pos, neu)], color=RED, label="negative")
    for i in range(3):
        ax.text(i, 73, f"{neu[i]} neu", ha="center", fontsize=7.5)
    ax.set_ylim(0, 80)
    ax.set_title("Sentiment labels per run (n = 71)", fontsize=9.5)
    ax.legend(fontsize=7, loc="lower left")
    ax = axes[1]
    cats = ["am\n(Ge'ez)", "am-latn", "en", "emoji\nonly", "wrong\nlanguage"]
    before, after = [17, 0, 11, 14, 29], [17, 17, 10, 14, 13]
    xs = range(len(cats))
    ax.bar([x - 0.2 for x in xs], before, 0.4, color="#B0BEC5", label="before")
    ax.bar([x + 0.2 for x in xs], after, 0.4, color=BLUE, label="after")
    ax.set_xticks(list(xs))
    ax.set_xticklabels(cats, fontsize=7.5)
    ax.set_title("Language detection before vs. after", fontsize=9.5)
    ax.legend(fontsize=7)
    ax = axes[2]
    groups = ["am (Ge'ez)", "am-latn", "en"]
    p, n0, ng = [11, 5, 9], [4, 10, 0], [2, 2, 1]
    ax.barh(groups, p, color=GREEN, label="positive")
    ax.barh(groups, n0, left=p, color="#B0BEC5", label="neutral")
    ax.barh(groups, ng, left=[a + b for a, b in zip(p, n0)], color=RED, label="negative")
    ax.set_title("Sentiment by language after fixes", fontsize=9.5)
    ax.legend(fontsize=7, loc="lower right")
    fig.tight_layout()
    save(fig, "results.png")


def evaluation():
    """Accuracy against the human gold labels (1,472 comments, Section 5.7)."""
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.9), gridspec_kw={"width_ratios": [1.15, 1]})
    ax = axes[0]
    groups = ["English", "Amharic\n(Ge'ez)", "Romanized\nAmharic", "Other\n(Oromo, emoji…)", "Overall"]
    acc = [85.5, 72.6, 41.8, 32.3, 64.6]
    n = [366, 657, 170, 279, 1472]
    colors = [GREEN, BLUE, ORANGE, GREY, NAVY]
    bars = ax.bar(groups, acc, color=colors)
    for b, a, k in zip(bars, acc, n):
        ax.text(b.get_x() + b.get_width() / 2, a + 1.5, f"{a:.1f}%\n(n={k})", ha="center", fontsize=8)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Accuracy (%)")
    ax.tick_params(axis="x", labelsize=8)
    ax.text(0.0, 1.02, "Accuracy per language group", transform=ax.transAxes, fontsize=9.5)
    ax = axes[1]
    labels = ["positive", "neutral", "negative"]
    cm = [[698, 403, 29], [26, 208, 13], [11, 39, 45]]
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(3), labels)
    ax.set_yticks(range(3), labels)
    ax.set_xlabel("System label")
    ax.set_ylabel("Human (gold) label")
    for i in range(3):
        for j in range(3):
            ax.text(j, i, cm[i][j], ha="center", va="center", color="white" if cm[i][j] > 350 else "black")
    ax.text(0.0, 1.02, "Confusion matrix (all languages)", transform=ax.transAxes, fontsize=9.5)
    fig.tight_layout()
    save(fig, "evaluation.png")


def finetune():
    """Test-split accuracy before and after the emoji fix and fine-tuning (Section 5.8)."""
    fig, ax = plt.subplots(figsize=(9.5, 3.9))
    groups = ["English\n(n=55)", "Amharic Ge'ez\n(n=99)", "Romanized\nAmharic (n=25)", "Other: Oromo,\nemoji (n=44)", "All\n(n=223)"]
    before = [90.9, 67.7, 40.0, 45.5, 65.9]
    emoji = [87.3, 72.7, 44.0, 75.0, 73.5]
    tuned = [87.3, 86.9, 72.0, 77.3, 83.4]
    xs = list(range(len(groups)))
    for off, vals, col, lab in ((-0.27, before, "#B0BEC5", "before (emoji deleted, original model)"),
                                (0, emoji, BLUE, "emoji kept, original model"),
                                (0.27, tuned, GREEN, "emoji kept, fine-tuned model")):
        bars = ax.bar([x + off for x in xs], vals, 0.26, color=col, label=lab)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 1, f"{v:.0f}", ha="center", fontsize=7.5)
    ax.set_xticks(xs)
    ax.set_xticklabels(groups, fontsize=8.5)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Accuracy on test comments (%)")
    ax.legend(fontsize=8, loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=3, frameon=False)
    fig.tight_layout()
    save(fig, "finetune.png")


if __name__ == "__main__":
    for f in (gantt, architecture, pipeline, usecases, activity, er, classes, sequences, statecharts, deployment, navigation, results, evaluation, finetune):
        f()
    print(sorted(os.listdir(OUT)))
