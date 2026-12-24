"""API keys in .env must not reach the database container (ADR-026)."""
import re
from pathlib import Path

COMPOSE = Path("infra/docker-compose.yml").read_text(encoding="utf-8")


def test_compose_never_passes_the_whole_env_file():
    assert not re.search(r"^\s*env_file:", COMPOSE, re.M)


def test_only_the_three_postgres_settings_are_passed():
    assert set(re.findall(r"\$\{(\w+)", COMPOSE)) == {"POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"}


def test_make_tells_compose_where_env_is():
    assert "docker compose --env-file .env" in Path("Makefile").read_text(encoding="utf-8")


def test_example_url_avoids_localhost():
    url = next(x for x in Path(".env.example").read_text(encoding="utf-8").splitlines() if x.startswith("DATABASE_URL="))
    assert "@127.0.0.1:" in url
