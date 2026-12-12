from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

CODE_CIVIL_ID = "LEGITEXT000006070721"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    legi_base_url: str = "https://echanges.dila.gouv.fr/OPENDATA/LEGI/"
    data_dir: Path = Path("data")

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def articles_dir(self) -> Path:
        return self.data_dir / "code_civil" / "articles"


def get_settings() -> Settings:
    return Settings()
