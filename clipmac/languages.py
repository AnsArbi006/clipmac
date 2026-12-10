"""Explicit source languages; Twitch metadata cannot override profile settings."""
import re


def language_for_clip(clip, cfg):
    """Use a configured streamer override, otherwise the existing default language."""
    raw_login = clip.get("streamer_login")
    if raw_login is None or raw_login == "":
        raw_login = clip.get("broadcaster_name", "")
    login = raw_login.strip().lower() if isinstance(raw_login, str) else ""
    if not re.fullmatch(r"[a-z0-9_]{3,25}", login):
        login = ""
    languages = cfg.get("streamer_languages", {})
    if not isinstance(languages, dict):
        raise ValueError("Streamer-Sprachen müssen als Zuordnung gespeichert sein.")
    language = languages.get(login, cfg.get("language", "de"))
    if language not in ("de", "en"):
        raise ValueError("Unterstützte Clip-Sprachen sind Deutsch (de) und Englisch (en).")
    return language
