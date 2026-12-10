"""Read-only YouTube measurements; absence is never synthesized as zero.

Official contracts checked 2026-12-10:
https://developers.google.com/youtube/analytics/channel_reports
https://developers.google.com/youtube/analytics/reference/reports/query
https://developers.google.com/youtube/analytics/metrics
https://developers.google.com/youtube/v3/docs/channels

The video-filter dimension extension of the basic activity report avoids a
channel-wide top-200 ranking. Every requested ID is queried, at most 200 at once.
Subscriber attribution on a video is limited to that video's watch page.
"""
from datetime import date, datetime
import json
import math
import re
import time
from zoneinfo import ZoneInfo

from .environment import require_live

METRICS = ("views", "likes", "comments", "shares", "estimatedMinutesWatched",
           "averageViewDuration", "averageViewPercentage", "subscribersGained", "subscribersLost")
COUNT_METRICS = {"views", "likes", "comments", "shares", "subscribersGained", "subscribersLost"}
TIMEZONE = "America/Los_Angeles"
_CHANNEL = re.compile(r"UC[A-Za-z0-9_-]{22}")
_VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")


class AnalyticsError(RuntimeError):
    """Only fixed safe messages are allowed across the dashboard boundary."""
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def safe_error(exc):
    if isinstance(exc, AnalyticsError):
        return exc
    code = getattr(getattr(exc, "resp", None), "status", None)
    reasons = set()
    try:
        payload = json.loads(getattr(exc, "content", b"{}"))
        reasons = {e.get("reason") for e in payload.get("error", {}).get("errors", []) if isinstance(e, dict)}
    except (ValueError, TypeError, AttributeError):
        pass
    if code == 401:
        return AnalyticsError("reauth_required", "Die YouTube-Analytics-Anmeldung ist abgelaufen. Bitte erneut verbinden.")
    if reasons & {"insufficientPermissions", "insufficient_scope"}:
        return AnalyticsError("missing_scope", "Die zusätzliche YouTube-Analytics-Lesefreigabe fehlt.")
    if reasons & {"accessNotConfigured", "serviceDisabled"}:
        return AnalyticsError("api_disabled", "Die YouTube Analytics API ist im Google-Projekt nicht aktiviert.")
    if code == 429 or reasons & {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"}:
        return AnalyticsError("quota", "Das Google-API-Kontingent ist derzeit ausgeschöpft. Später erneut versuchen.")
    if code == 403:
        return AnalyticsError("forbidden", "YouTube erlaubt diesen Statistikzugriff nicht. Kanal und Lesefreigabe prüfen.")
    if code == 400:
        return AnalyticsError("unsupported_query", "YouTube unterstützt diese Statistikabfrage nicht.")
    return AnalyticsError("request_failed", "YouTube-Statistiken konnten nicht abgerufen werden. Verbindung und Anmeldung prüfen.")


def _channel_id(value):
    if not isinstance(value, str) or not _CHANNEL.fullmatch(value):
        raise AnalyticsError("invalid_channel", "Ungültige YouTube-Kanal-ID.")
    return value


def _execute(request):
    try:
        result = request.execute(num_retries=0)
    except Exception as exc:
        raise safe_error(exc) from None
    if not isinstance(result, dict):
        raise AnalyticsError("invalid_response", "YouTube hat keine lesbare Statistikantwort geliefert.")
    return result


def _number(value, integer=False):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
        if not math.isfinite(number) or number < 0 or integer and not number.is_integer():
            return None
        return int(number) if integer else number
    except (TypeError, ValueError, OverflowError):
        return None


def fetch_channel_totals(data_service, channel_id, now=None):
    """Current channel counters, not a sum of local clips or a period report.

    subscriberCount is rounded down to three significant figures by YouTube;
    videoCount includes public videos only. Hidden subscriber counts stay None.
    """
    require_live("YouTube-Kanalstatistiken abrufen")
    _channel_id(channel_id)
    try:
        response = _execute(data_service.channels().list(part="snippet,statistics", id=channel_id))
    except Exception as exc:
        raise safe_error(exc) from None
    items = response.get("items", [])
    if len(items) != 1 or items[0].get("id") != channel_id:
        raise AnalyticsError("channel_unavailable", "YouTube hat keine Statistiken für den gewählten Kanal geliefert.")
    stats = items[0].get("statistics") or {}
    hidden = stats.get("hiddenSubscriberCount") is True
    created = items[0].get("snippet", {}).get("publishedAt")
    created_at = created_date = None
    try:
        parsed = datetime.fromisoformat(created.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            created_at = parsed.timestamp()
            created_date = parsed.astimezone(ZoneInfo(TIMEZONE)).date().isoformat()
    except (ValueError, TypeError, AttributeError, OverflowError):
        pass
    return {"channel_id": channel_id, "views": _number(stats.get("viewCount"), True),
            "subscriber_count": None if hidden else _number(stats.get("subscriberCount"), True),
            "subscriber_count_hidden": hidden, "subscriber_count_rounded": True,
            "video_count": _number(stats.get("videoCount"), True), "video_count_scope": "public_only",
            "created_at": created_at, "channel_created_date": created_date,
            "observed_at": time.time() if now is None else now}


def _rows(response, dimension=None):
    headers = response.get("columnHeaders") or []
    names = [h.get("name") for h in headers if isinstance(h, dict)]
    rows = response.get("rows") or []
    if len(set(names)) != len(names) or rows and (len(names) != len(headers) or dimension and dimension not in names):
        raise AnalyticsError("invalid_response", "YouTube hat unvollständige Statistikspalten geliefert.")
    result = []
    for row in rows:
        if not isinstance(row, list) or len(row) != len(names):
            raise AnalyticsError("invalid_response", "YouTube hat eine unvollständige Statistikzeile geliefert.")
        values = dict(zip(names, row))
        item = {key: _number(values.get(key), key in COUNT_METRICS) for key in METRICS}
        if dimension:
            item[dimension] = values[dimension]
        result.append(item)
    return result


def fetch_reports(analytics_service, channel_id, video_ids, start_date, end_date):
    """Channel totals/daily series plus complete queries of explicitly known IDs.

    Dates are inclusive Pacific reporting days. A completed query does not prove
    that YouTube has finalized its most recent data; missing rows remain absent.
    The channel summary is an independent unfiltered query (not per-video sums).
    """
    require_live("YouTube-Analytics-Berichte abrufen")
    _channel_id(channel_id)
    try:
        first, last = date.fromisoformat(start_date), date.fromisoformat(end_date)
        if first > last:
            raise ValueError()
    except (ValueError, TypeError):
        raise AnalyticsError("invalid_period", "Bitte einen gültigen Statistikzeitraum angeben.") from None
    if not isinstance(video_ids, (list, tuple)) or any(not isinstance(v, str) or not _VIDEO.fullmatch(v) for v in video_ids):
        raise AnalyticsError("invalid_video", "Die Liste der YouTube-Video-IDs ist ungültig.")
    requested = list(dict.fromkeys(video_ids))
    common = {"ids": "channel==" + channel_id, "startDate": start_date, "endDate": end_date,
              "metrics": ",".join(METRICS)}

    def query(**kwargs):
        try:
            return _execute(analytics_service.reports().query(**common, **kwargs))
        except Exception as exc:
            raise safe_error(exc) from None

    summaries = _rows(query(maxResults=1))
    if len(summaries) > 1:
        raise AnalyticsError("invalid_response", "YouTube hat mehrdeutige Kanalsummen geliefert.")
    summary = summaries[0] if summaries else {key: None for key in METRICS}
    daily, seen_days = [], set()
    # Pagination, not an arbitrary top-N daily sample. Bound by the date range.
    for start in range(1, (last-first).days + 202, 200):
        page = _rows(query(dimensions="day", sort="day", maxResults=200, startIndex=start), "day")
        for item in page:
            try:
                day = date.fromisoformat(item["day"])
            except (ValueError, TypeError):
                raise AnalyticsError("invalid_response", "YouTube hat einen ungültigen Berichtstag geliefert.") from None
            if not first <= day <= last or item["day"] in seen_days:
                raise AnalyticsError("invalid_response", "YouTube hat widersprüchliche Berichtstage geliefert.")
            seen_days.add(item["day"])
        daily.extend(page)
        if len(page) < 200:
            break
    videos = {}
    for offset in range(0, len(requested), 200):
        chunk = requested[offset:offset+200]
        kwargs = {"filters": "video==" + ",".join(chunk), "maxResults": 200}
        if len(chunk) > 1:
            kwargs.update(dimensions="video", sort="-views")
        page = _rows(query(**kwargs), "video" if len(chunk) > 1 else None)
        if len(page) > len(chunk):
            raise AnalyticsError("invalid_response", "YouTube hat widersprüchliche Videozeilen geliefert.")
        for item in page:
            video_id = item.pop("video", chunk[0])
            if video_id not in chunk or video_id in videos:
                raise AnalyticsError("invalid_response", "YouTube hat eine unerwartete Videozuordnung geliefert.")
            videos[video_id] = item
    missing = [vid for vid in requested if vid not in videos]
    last_day = max(seen_days) if seen_days else None
    return {"channel_id": channel_id, "start_date": start_date, "end_date": end_date, "timezone": TIMEZONE,
            "summary": summary, "daily": daily, "videos": videos, "observed_at": time.time(),
            "coverage": {"requested_videos": len(requested), "queried_videos": len(requested),
                         "returned_videos": len(videos), "missing_video_ids": missing,
                         "complete": not missing and bool(summaries) and all(v is not None for v in summary.values()),
                         "queries_complete": True, "truncated": False, "last_reported_day": last_day,
                         "period_complete": False, "data_may_be_delayed": True,
                         "video_scope": "requested_ids_only", "channel_scope": "entire_channel",
                         "subscriber_attribution": "video_watch_page_only"}}
