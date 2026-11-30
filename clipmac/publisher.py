import json
from pathlib import Path

from .state import RUNTIME, atomic_json, settings
from .environment import require_live
from . import accounts

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
CLIENT = RUNTIME / "credentials" / "youtube_client.json"
TOKEN = RUNTIME / "credentials" / "youtube_token.json"


class UploadLimitReached(RuntimeError):
    """YouTube explicitly rejected this upload before creating a video."""


class UploadProjectQuotaReached(RuntimeError):
    """Google explicitly rejected the daily video-upload project quota."""


def is_upload_project_quota_error(exc):
    try:
        error = json.loads(exc.content).get("error", {})
        return (exc.resp.status == 429
                and "Video Uploads per day" in error.get("message", "")
                and any(e.get("reason") == "rateLimitExceeded" for e in error.get("errors", [])))
    except (AttributeError, ValueError, TypeError):
        return False


def is_upload_limit_error(exc):
    try:
        payload = json.loads(exc.content)
        return exc.resp.status == 400 and any(
            item.get("reason") == "uploadLimitExceeded"
            for item in payload.get("error", {}).get("errors", []))
    except (AttributeError, ValueError, TypeError):
        return False


def save_client(payload):
    require_live("Google-OAuth-Konfiguration speichern")
    installed = payload.get("installed", {})
    if not installed.get("client_id") or not installed.get("client_secret"):
        raise ValueError("Bitte die JSON-Datei einer Google OAuth-Desktop-App wählen.")
    # Only Google's official OAuth endpoints may receive the browser login.
    if installed.get("auth_uri") != "https://accounts.google.com/o/oauth2/auth" or installed.get("token_uri") != "https://oauth2.googleapis.com/token":
        raise ValueError("Unbekannte OAuth-Endpunkte in der Google-Datei.")
    atomic_json(CLIENT, payload, private=True)


def _transport():
    import httplib2
    transport = httplib2.Http(timeout=30)
    # Resumable uploads use 308 as Resume Incomplete, not a redirect.
    transport.redirect_codes = frozenset(transport.redirect_codes) - {308}
    return transport


def connect():
    require_live("YouTube-Konto verbinden")
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google_auth_httplib2 import AuthorizedHttp
    from googleapiclient.discovery import build
    if not CLIENT.exists():
        raise RuntimeError("Die Google-Grundeinrichtung fehlt. Einmalig die OAuth-Desktop-Datei in den erweiterten Einstellungen hinterlegen.")
    accounts.ensure_legacy()
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES)
    credentials = flow.run_local_server(host="localhost", port=0, timeout_seconds=180,
                                       prompt="select_account consent", access_type="offline",
                                       authorization_prompt_message="Google-Anmeldung im Browser geöffnet.",
                                       success_message="YouTube-Kanal verbunden. Du kannst dieses Fenster schließen.")
    service = build("youtube", "v3", http=AuthorizedHttp(credentials, http=_transport()), cache_discovery=False)
    channels = service.channels().list(part="snippet", mine=True).execute(num_retries=0).get("items", [])
    if len(channels) != 1:
        raise RuntimeError("Bitte bei Google genau den gewünschten YouTube-Kanal auswählen.")
    channel = channels[0]
    accounts.register(channel["id"], channel["snippet"]["title"], json.loads(credentials.to_json()))
    return channel["snippet"]["title"]


def service_for_channel(channel_id):
    require_live("YouTube-Zugriff")
    from google_auth_httplib2 import AuthorizedHttp, Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    if not channel_id:
        raise RuntimeError("YouTube ist noch nicht verbunden.")
    accounts.ensure_legacy()
    token = accounts.token_path(channel_id)
    if not token.is_file():
        raise RuntimeError("Für diesen YouTube-Kanal fehlt die Anmeldung. Bitte den Kanal erneut verbinden.")
    credentials = Credentials.from_authorized_user_file(str(token), SCOPES)
    transport = _transport()
    if credentials.expired and credentials.refresh_token:
        from google.auth.exceptions import RefreshError
        try:
            credentials.refresh(Request(transport))
        except RefreshError as exc:
            raise RuntimeError("YouTube-Anmeldung abgelaufen oder widerrufen. Im Dashboard den betroffenen Kanal erneut verbinden.") from exc
        atomic_json(token, json.loads(credentials.to_json()), private=True)
    if not credentials.valid:
        raise RuntimeError("Bitte diesen YouTube-Kanal erneut verbinden.")
    service = build("youtube", "v3", http=AuthorizedHttp(credentials, http=transport), cache_discovery=False)
    channels = service.channels().list(part="id", mine=True).execute(num_retries=0).get("items", [])
    if [c["id"] for c in channels] != [channel_id]:
        raise RuntimeError("Der angemeldete YouTube-Kanal stimmt nicht mit dem Zielkanal überein. Upload gesperrt.")
    return service


def upload_body(metadata):
    return {
        "snippet": {"title": metadata["title"][:100], "description": metadata["description"][:4900],
                    "tags": metadata["tags"], "categoryId": "24", "defaultLanguage": "de"},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": metadata.get("made_for_kids", False) is True},
    }


def upload(service, result):
    require_live("YouTube-Upload")
    from .telegram_review import require_approval
    require_approval(result)
    from googleapiclient.http import MediaFileUpload
    path = Path(result["file"])
    if not path.is_file():
        raise RuntimeError("Fertige Videodatei fehlt.")
    request = service.videos().insert(part="snippet,status", body=upload_body(result["metadata"]),
                                      media_body=MediaFileUpload(str(path), mimetype="video/mp4", chunksize=8*1024*1024, resumable=True),
                                      notifySubscribers=False)
    response = None
    while response is None:
        try:
            _, response = request.next_chunk(num_retries=2)
        except Exception as exc:
            if is_upload_project_quota_error(exc):
                raise UploadProjectQuotaReached("Google-API-Tageskontingent für Video-Uploads erreicht; Upload abgelehnt.") from exc
            if is_upload_limit_error(exc):
                raise UploadLimitReached("YouTube-Tageslimit erreicht; Upload wurde abgelehnt.") from exc
            raise
    if not response.get("id"):
        raise RuntimeError("YouTube hat keine Video-ID zurückgegeben.")
    return {"id": response["id"], "privacy": response.get("status", {}).get("privacyStatus", "unknown")}


def find_confirmed_upload(service, job):
    """Read-only reconciliation; ambiguous or absent matches never trigger a retry."""
    require_live("YouTube-Upload-Abgleich")
    path = Path(job['result']['file'])
    if not path.is_file():
        return None
    expected = upload_body(job['result']['metadata'])['snippet']
    channel = service.channels().list(part='contentDetails', mine=True).execute()
    playlist = channel['items'][0]['contentDetails']['relatedPlaylists']['uploads']
    recent = service.playlistItems().list(part='contentDetails', playlistId=playlist, maxResults=50).execute()
    ids = [v['contentDetails']['videoId'] for v in recent.get('items', [])]
    if not ids:
        return None
    videos = service.videos().list(part='snippet,status,fileDetails', id=','.join(ids)).execute()
    return unique_upload_match(videos.get('items', []), expected, path.stat().st_size, job['updated'])


def unique_upload_match(videos, expected, size, attempted_at):
    from datetime import datetime
    matches = []
    for video in videos:
        snippet, status = video.get('snippet', {}), video.get('status', {})
        try:
            published = datetime.fromisoformat(snippet['publishedAt'].replace('Z', '+00:00')).timestamp()
            same_size = int(video.get('fileDetails', {}).get('fileSize', -1)) == size
        except (KeyError, ValueError, TypeError):
            continue
        if (same_size and snippet.get('title') == expected['title']
                and snippet.get('description', '') == expected['description']
                and abs(published - attempted_at) <= 7200
                and status.get('uploadStatus') in {'uploaded', 'processed'}):
            matches.append({'id': video['id'], 'published': published,
                            'privacy': status.get('privacyStatus', 'unknown')})
    return matches[0] if len(matches) == 1 else None
