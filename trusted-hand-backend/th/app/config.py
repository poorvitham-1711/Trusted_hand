from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./trusted_hand.db"
    secret_key: str = "dev-only-secret-change-me-before-deploying-0123456789"
    access_token_minutes: int = 480
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    demo_mode: bool = True
    pan_demo_mode: bool = False
    seed_demo_data: bool = True
    upload_dir: str = "./uploads"
    email_smtp_host: str | None = None
    email_smtp_port: int = 587
    email_smtp_username: str | None = None
    email_smtp_password: str | None = None
    email_from: str = "Trusted Hand <no-reply@trusted-hand.local>"
    email_smtp_starttls: bool = True
    model_config = SettingsConfigDict(env_file=".env")

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
