"""Optional read-only consent, isolated from every upload credential and target.

No registration, activation, legacy migration or automatic authorization here.
status() is local only; connect() must be invoked explicitly by the dashboard.
"""
import json
import math
import threading
import time

from . import accounts
from .environment import require_live
from .state import RUNTIME, atomic_json
from .youtube_analytics import AnalyticsError, safe_error, _channel_id, _execute

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
_LOCK = threading.RLock()


def token_path(channel_id):
    return RUNTIME / "credentials" / "youtube_analytics" / (_channel_id(channel_id) + ".json")


def _account(channel_id):
    _channel_id(channel_id)
    try:
        account = accounts._read()["accounts"].get(channel_id)
    except Exception:
        raise AnalyticsError("registry_invalid", "Die lokale YouTube-Kanalliste ist nicht lesbar.") from None
    if not account:
        raise AnalyticsError("unknown_channel", "Diesen YouTube-Kanal zuerst regulär im Studio verbinden.")
    return account


def _scope_set(value):
    if isinstance(value, str):
        return set(value.split())
    return set(value) if isinstance(value, (list, tuple, set)) and all(isinstance(s, str) for s in value) else set()


def _check_payload(payload, channel_id):
    if not isinstance(payload, dict) or payload.get("clipmac_channel_id") != channel_id:
        raise AnalyticsError("identity_mismatch", "Der Analytics-Zugang ist nicht an diesen Kanal gebunden. Bitte erneut verbinden.")
    scopes = _scope_set(payload.get("scopes"))
    if not set(SCOPES) <= scopes:
        raise AnalyticsError("missing_scope", "Die separate YouTube-Analytics-Lesefreigabe fehlt oder ist unvollständig.")
    if scopes != set(SCOPES):
        raise AnalyticsError("unexpected_scopes", "Google hat zusätzliche Rechte zusammengefasst. Dieser Statistikzugang wird nicht übernommen; die Upload-Anmeldung bleibt unverändert.")
    if payload.get("token_uri") != "https://oauth2.googleapis.com/token":
        raise AnalyticsError("invalid_credentials", "Die lokale Analytics-Anmeldung ist ungültig. Bitte erneut verbinden.")
    if not all(payload.get(key) for key in ("refresh_token", "client_id", "client_secret")):
        raise AnalyticsError("reauth_required", "Der dauerhafte Analytics-Zugang fehlt. Bitte erneut verbinden.")


def _read(channel_id):
    path = token_path(channel_id)
    if not path.is_file():
        raise AnalyticsError("not_connected", "YouTube Analytics ist für diesen Kanal noch nicht verbunden.")
    try:
        payload = json.loads(path.read_text())
    except (OSError, ValueError, TypeError):
        raise AnalyticsError("invalid_credentials", "Die lokale Analytics-Anmeldung ist nicht lesbar. Bitte erneut verbinden.") from None
    _check_payload(payload, channel_id)
    return payload


def status(channel_id):
    """Safe local capability only; presence never promises current API access."""
    connected_at = None
    try:
        _account(channel_id)
        payload = _read(channel_id)
        connected_at = payload.get("clipmac_connected_at")
        if isinstance(connected_at, bool) or not isinstance(connected_at, (int, float)) or not math.isfinite(connected_at):
            connected_at = None
        return {"connected": True, "state": "configured", "channel_id": channel_id,
                "connected_at": connected_at, "verified": False,
                "message": "Separate Lesefreigabe lokal vorhanden; Gültigkeit wird beim Abruf geprüft."}
    except AnalyticsError as exc:
        return {"connected": False, "state": exc.code, "channel_id": channel_id,
                "connected_at": connected_at, "verified": False, "message": str(exc)}


def _transport():
    import httplib2
    return httplib2.Http(timeout=30)


def _check_scopes(credentials):
    granted = credentials.granted_scopes
    scopes = _scope_set(credentials.scopes if granted is None else granted)
    if not set(SCOPES) <= scopes:
        raise AnalyticsError("missing_scope", "Google hat die beiden benötigten Analytics-Leserechte nicht eindeutig erteilt.")
    if scopes != set(SCOPES):
        # Google can return an earlier combined grant. Never silently store an
        # upload/manage-capable token as our optional read-only connection.
        raise AnalyticsError("unexpected_scopes", "Google hat zusätzliche Rechte zusammengefasst. Dieser Statistikzugang wird nicht übernommen; die Upload-Anmeldung bleibt unverändert.")
    return scopes


def _services(credentials, channel_id):
    from google_auth_httplib2 import AuthorizedHttp
    from googleapiclient.discovery import build
    transport = AuthorizedHttp(credentials, http=_transport())
    data = build("youtube", "v3", http=transport, cache_discovery=False)
    channels = _execute(data.channels().list(part="id", mine=True)).get("items", [])
    if [channel.get("id") for channel in channels] != [channel_id]:
        raise AnalyticsError("identity_mismatch", "Der bei Google gewählte Kanal stimmt nicht mit dem Statistikziel überein. Zugang nicht übernommen.")
    analytics = build("youtubeAnalytics", "v2", http=transport, cache_discovery=False)
    return data, analytics


def _save(credentials, channel_id, connected_at):
    scopes = _check_scopes(credentials)
    payload = json.loads(credentials.to_json())
    payload.update(scopes=sorted(scopes), clipmac_channel_id=channel_id, clipmac_connected_at=connected_at)
    _check_payload(payload, channel_id)
    atomic_json(token_path(channel_id), payload, private=True)


def connect(channel_id):
    require_live("YouTube Analytics verbinden")
    _account(channel_id)
    from google_auth_oauthlib.flow import InstalledAppFlow
    client = RUNTIME / "credentials" / "youtube_client.json"
    try:
        installed = json.loads(client.read_text())["installed"]
        if (installed.get("auth_uri") != "https://accounts.google.com/o/oauth2/auth"
                or installed.get("token_uri") != "https://oauth2.googleapis.com/token"
                or not installed.get("client_id") or not installed.get("client_secret")):
            raise ValueError()
    except (OSError, ValueError, KeyError, TypeError):
        raise AnalyticsError("client_missing", "Die gültige Google-OAuth-Grundeinrichtung fehlt.") from None
    try:
        flow = InstalledAppFlow.from_client_secrets_file(str(client), SCOPES)
        credentials = flow.run_local_server(host="localhost", port=0, timeout_seconds=180,
                                            prompt="select_account consent", access_type="offline",
                                            include_granted_scopes="false",
                                            authorization_prompt_message="Google-Anmeldung für Statistiken im Browser geöffnet.",
                                            success_message="Google-Freigabe empfangen. ClipMac prüft jetzt die Kanalzuordnung; Ergebnis im Dashboard.")
        _check_scopes(credentials)
        if not credentials.refresh_token:
            raise AnalyticsError("reauth_required", "Google hat keinen dauerhaften Analytics-Zugang erteilt. Bitte erneut verbinden.")
        _services(credentials, channel_id)
        with _LOCK:
            _account(channel_id)
            _save(credentials, channel_id, time.time())
    except Exception as exc:
        raise safe_error(exc) from None
    return status(channel_id)


def services_for_channel(channel_id):
    """Returns (Data API, Analytics API), with one isolated-token identity check."""
    require_live("YouTube-Analytics-Zugriff")
    _account(channel_id)
    from google.oauth2.credentials import Credentials
    from google_auth_httplib2 import Request
    from google.auth.exceptions import RefreshError
    with _LOCK:
        payload = _read(channel_id)
        try:
            # Do not supply requested scopes here: that could hide a token that
            # was saved without the required consent.
            credentials = Credentials.from_authorized_user_info(payload)
            _check_scopes(credentials)
            refreshed = False
            if credentials.expired:
                try:
                    credentials.refresh(Request(_transport()))
                except RefreshError:
                    raise AnalyticsError("reauth_required", "YouTube Analytics wurde widerrufen oder ist abgelaufen. Bitte erneut verbinden.") from None
                refreshed = True
                _check_scopes(credentials)
            if not credentials.valid:
                raise AnalyticsError("reauth_required", "Die YouTube-Analytics-Anmeldung ist ungültig. Bitte erneut verbinden.")
            services = _services(credentials, channel_id)
            if refreshed:
                _save(credentials, channel_id, payload.get("clipmac_connected_at"))
            return services
        except Exception as exc:
            raise safe_error(exc) from None


def service_for_channel(channel_id):
    return services_for_channel(channel_id)[1]


def data_service_for_channel(channel_id):
    return services_for_channel(channel_id)[0]
