# app/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server
    port: int = 5000
    env: str = "development"

    # Database
    database_url: str
    database_connect_timeout_seconds: int = 10

    # Google OAuth2 (for connecting a user's own account)
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str

    # YouTube Data API key (server-side, for fetching ANY public channel)
    youtube_api_key: str

    # LLM API keys (MiniMax primary, OpenRouter fallback)
    minimax_api_key: str = ""
    openrouter_api_key: str = ""

    # Session
    session_secret_key: str
    # Server-side sessions: absolute lifetime and inactivity timeout.
    session_absolute_hours: int = 168
    session_idle_minutes: int = 120
    # Brute-force protection: failed logins per email before a lockout.
    login_max_failures: int = 5
    login_lockout_minutes: int = 15

    # App
    app_url: str = "http://localhost:5000"
    frontend_url: str = "http://localhost:3000"
    scheduler_enabled: bool = False
    scheduler_startup_delay_seconds: int = 60
    scheduler_run_analysis: bool = False
    analysis_auto_run_enabled: bool = True
    analysis_scheduler_interval_minutes: int = 1
    analysis_scheduler_workspace_limit: int = 2
    analysis_worker_batch_size: int = 10
    analysis_worker_max_batches_per_run: int = 5
    analysis_worker_stale_after_minutes: int = 10
    # When false, every comment is analysed instead of only comments that
    # mention the workspace's channel name or brand aliases.
    analysis_require_brand_mention: bool = True
    # Aspect sentiment from the clause that mentions the aspect (true) or from
    # the whole comment (false, the original behaviour; useful for comparison).
    analysis_aspect_clause_level: bool = True
    # Amharic sentiment model: a local folder (the team's fine-tuned model, see
    # scripts/finetune_sentiment.py) or a Hugging Face model id. A missing
    # folder falls back to the original Davlan/afrisenti-twitter-sentiment-afroxlmr-large.
    amharic_sentiment_model: str = "models/afroxlmr-smmci"
    # Send every non-English comment (Afaan Oromo, emoji only, other) to that
    # model; English stays with the English model. Chosen on the validation split.
    sentiment_non_english_to_amharic_model: bool = True
    ingestion_run_text_processing: bool = False

    # Email delivery (verification + password reset).
    # email_provider: "" (console in development), "console", "smtp", "brevo" or "resend".
    email_provider: str = ""
    email_from: str = "Social Media Monitoring <noreply@example.com>"
    resend_api_key: str = ""
    brevo_api_key: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    # When true, unverified users cannot connect a YouTube account.
    # New accounts must open the e-mail link before using anything but their account.
    require_email_verification: bool = True

    # Platform administrators: comma-separated emails that are made admin at
    # startup and on login/registration. Further admins are promoted from the
    # admin dashboard. Removing an email here does not demote that admin.
    admin_emails: str = ""

    @property
    def admin_email_list(self) -> list[str]:
        return [e.strip().lower() for e in self.admin_emails.split(",") if e.strip()]

    @property
    def allowed_origins(self) -> list[str]:
        """Origins allowed to send cookie-authenticated, state-changing requests."""
        return sorted({o.rstrip("/") for o in (self.frontend_url, self.app_url) if o})

    @property
    def is_production(self) -> bool:
        return self.env == "production"


settings = Settings()  # type: ignore[call-arg]
