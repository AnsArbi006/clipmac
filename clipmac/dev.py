"""Isolated dashboard with synthetic records, no accounts or upload workers."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import os
import shutil
import time


def seed(with_video=False):
    from .environment import DEVELOPMENT
    if not DEVELOPMENT:
        raise RuntimeError("Synthetische Daten nur mit python -m clipmac.dev erzeugen.")
    from .state import RUNTIME, Store, DEFAULTS, atomic_json
    store = Store()
    if not (RUNTIME / "settings.json").exists():
        atomic_json(RUNTIME / "settings.json", {**DEFAULTS, "streamers": ["demo_creator"],
                    "publish_enabled": False, "publish_batch_size": 5})
    for index, status in enumerate(("ready", "published", "failed"), start=1):
        clip_id = f"synthetic-{index}"
        folder = RUNTIME / "clips" / clip_id
        if store.get(clip_id):
            continue
        folder.mkdir(parents=True, exist_ok=True)
        now = time.time()
        clip = {"id": clip_id, "broadcaster_name": "Demo Creator", "streamer_login": "demo_creator",
                "title": f"Synthetisches Beispiel {index}", "duration": 4, "view_count": 100 * index,
                "thumbnail_url": "/dev-thumbnail.svg", "url": "", "video_id": "", "game_name": "Demo",
                "created_at": datetime.fromtimestamp(now, timezone.utc).isoformat()}
        store.add(clip)
        if with_video:
            from .media import binary, run
            run([binary("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
                 "testsrc2=size=360x640:rate=15", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
                 "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", folder / "final.mp4"], timeout=60)
        result = {"file": str(folder / "final.mp4") if with_video else "", "render": {"width": 360, "height": 640, "duration": 4},
                  "metadata": {"title": clip["title"], "description": "#SyntheticDemo", "tags": ["SyntheticDemo"]},
                  "synthetic": True}
        store.update(clip_id, status, result=result, error="Synthetischer Fehler zum Testen" if status == "failed" else "",
                     youtube_id="synthetic-video" if status == "published" else "", published=now-9000 if status == "published" else None)
        if status == "published":
            job = store.get(clip_id)
            for age, views, likes in ((3660, 120, 4), (7260, 290, 9)):
                store.record_performance(job, {"availability": "public", "views": views, "likes": likes, "comments": 2},
                                         now-9000+age, now-9000)


def _studio_profiles():
    """Presentation only: intentionally invalid external IDs, never OAuth records."""
    from .state import DEFAULTS
    common = {**deepcopy(DEFAULTS), "publish_enabled": False, "connected": False,
              "synthetic": True, "description_template": "#SyntheticDemo",
              "publish_batch_size": 3, "publish_batch_interval_minutes": 60,
              "daily_publish_limit": 10, "require_split_facecam": True,
              "telegram_approval_required": False, "made_for_kids": False,
              "auto_expand_lookback": True, "max_lookback_hours": 720}
    return [
        {**deepcopy(common), "channel_id": "demo-studio-clips", "channel_title": "Demo · Clip-Kanal",
         "enabled": True, "content_type": "clips", "streamers": ["demo_luna", "demo_nova"],
         "streamer_daily_limits": {"demo_luna": 5, "demo_nova": 5},
         "streamer_languages": {"demo_luna": "de", "demo_nova": "en"}},
        {**deepcopy(common), "channel_id": "demo-studio-stories", "channel_title": "Demo · Geschichten",
         "enabled": False, "content_type": "black_stories", "streamers": [],
         "streamer_daily_limits": {}, "streamer_languages": {}, "auto_expand_lookback": False},
    ]


def seed_studio(with_video=False):
    """Opt-in, idempotent examples; never replace the default three-record fixture."""
    from .environment import DEVELOPMENT
    if not DEVELOPMENT:
        raise RuntimeError("Die Studio-Testansicht benötigt den Entwicklungsmodus.")
    from .state import RUNTIME, Store, atomic_json
    from .daily_limit import day_window
    store = Store()
    profiles = _studio_profiles()
    if not (RUNTIME / "settings.json").exists():
        # Persist only non-account settings. The fake profiles below are read-only
        # presentation objects, not entries in the account/profile registries.
        cfg = {key: value for key, value in profiles[0].items()
               if key not in {"channel_id", "channel_title", "connected", "synthetic", "enabled"}}
        atomic_json(RUNTIME / "settings.json", cfg)
    examples = [
        ("ready", "Ein fertiger Moment wartet auf Prüfung", "demo_luna", 0),
        ("ready", "Fertiger Schnitt mit offenem Problembericht", "demo_nova", 0),
        ("editing", "Wortuntertitel werden gerade gerendert", "demo_luna", 0),
        ("queued", "Nächster Clip in der Warteschlange", "demo_nova", 0),
        ("failed", "Schnitt fehlgeschlagen: Videospur nicht lesbar", "demo_luna", 0),
        ("policy_blocked", "Facecam-Prüfung benötigt eine Korrektur", "demo_nova", 0),
        ("upload_unknown", "Uploadausgang unklar – zuerst abgleichen", "demo_nova", 0),
        ("published", "Heute veröffentlichtes Demo-Video", "demo_luna", 0),
        ("uploaded_private", "Privater Upload verbraucht ebenfalls einen Platz", "demo_nova", 0),
        ("ready", "Importierte Geschichte wartet auf Aktivierung", "import", 1),
        ("failed", "Importdatei fehlt – erneuter Import erforderlich", "import", 1),
        ("published", "Veröffentlichte synthetische Geschichte", "import", 1),
    ]
    now = time.time()
    start = day_window(now)[0]
    preview = RUNTIME / "demo" / "studio-preview.mp4"
    if with_video and not preview.exists():
        from .media import binary, run
        preview.parent.mkdir(parents=True, exist_ok=True)
        run([binary("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
             "testsrc2=size=360x640:rate=15", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
             "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", preview], timeout=60)
    for index, (status, title, source, profile_index) in enumerate(examples, 1):
        clip_id = f"studio-synthetic-{index:02}"
        folder = RUNTIME / "clips" / clip_id
        existing = store.get(clip_id)
        # Restarting the preview must retain user test feedback/status changes.
        if existing:
            if with_video and not existing["result"].get("file") and status not in {"queued", "editing", "failed"}:
                folder.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(preview, folder / "final.mp4")
                store.update(clip_id, existing["status"], result={**existing["result"], "file": str(folder / "final.mp4")})
            continue
        folder.mkdir(parents=True, exist_ok=True)
        clip = {"id": clip_id, "title": title, "broadcaster_name": source.replace("_", " ").title(),
                "streamer_login": source, "duration": 4, "view_count": 2400 - index * 130,
                "thumbnail_url": "/dev-thumbnail.svg", "url": "", "video_id": "", "game_name": "Synthetische Demo",
                "created_at": datetime.fromtimestamp(now - 300, timezone.utc).isoformat()}
        if profile_index:
            clip["source_kind"] = "manual_import"
        store.add(clip, target_channel_id=profiles[profile_index]["channel_id"])
        output = with_video and status not in {"queued", "editing", "failed"}
        if output:
            shutil.copyfile(preview, folder / "final.mp4")
        result = {"file": str(folder / "final.mp4") if output else "", "synthetic": True,
                  "metadata": {"title": title, "description": "#SyntheticDemo", "tags": ["SyntheticDemo"]},
                  "render": {"width": 360, "height": 640, "duration": 4},
                  "imported_final": bool(profile_index)}
        error = title if status in {"failed", "policy_blocked", "upload_unknown"} else ""
        store.update(clip_id, status, result=result, error=error,
                     published=max(start, now - index * 20) if status in {"published", "uploaded_private"} else None)
        if index == 2:
            store.add_report(clip_id, "Synthetischer Testbericht: Untertitel verdeckt den wichtigen Bildbereich.", 1.2, profiles[0])
        if status == "published":
            job = store.get(clip_id)
            store.record_performance(job, {"availability": "public", "views": 420, "likes": 18, "comments": 3}, now, job["published"])


def studio_fixture_snapshot(state, store, now=None):
    """Build fake account presentation using real read-only plan/budget logic."""
    from .environment import DEVELOPMENT
    if not DEVELOPMENT:
        raise RuntimeError("Die Studio-Testansicht benötigt den Entwicklungsmodus.")
    from .studio import build_plan
    from .reports import daily_report
    now = time.time() if now is None else now
    profiles = _studio_profiles()
    accounts = {"items": [{"id": p["channel_id"], "title": p["channel_title"], "active": index == 0,
                            "connected": False, "connected_at": None, "synthetic": True}
                           for index, p in enumerate(profiles)],
                "active_id": profiles[0]["channel_id"], "oauth_client_configured": False, "synthetic": True}
    plans = []
    for profile in profiles:
        profile["daily_publish"] = store.daily_publish_status(profile, now)
        subset = {**state, "settings": profile, "active": False, "daily_publish": profile["daily_publish"],
                  "publish_batch": None, "next_publish": None, "upload_blocked_until": 0,
                  "jobs": [job for job in state["jobs"] if job["target_channel_id"] == profile["channel_id"]]}
        plans.append(build_plan(subset, accounts, now))
    return {"accounts": accounts, "profiles": profiles, "report": daily_report(state, now), "synthetic": True,
            "plan": {"items": [item for plan in plans for item in plan["items"]], "next_window_at": None,
                     "timezone": "Europe/Berlin", "paused": True, "estimated": True,
                     "per_batch": 3, "interval_minutes": 60}}


def install_studio_fixture():
    """Install presentation wrappers before serve(), without touching execution guards.

    Fake account IDs are deliberately unusable for OAuth. No accounts/profiles
    registry or credentials are written, and real settings remain paused.
    """
    from .environment import DEVELOPMENT
    if not DEVELOPMENT:
        raise RuntimeError("Die Studio-Testansicht benötigt den Entwicklungsmodus.")
    from .engine import Engine
    from . import studio
    if getattr(Engine.snapshot, "_synthetic_studio", False):
        return
    original = Engine.snapshot

    def engine_snapshot(self):
        state = original(self)
        profile = _studio_profiles()[0]
        # Engine startup correctly recovers interrupted encoding to queued.
        # Only the explicitly synthetic presentation shows this example midway
        # through rendering; no worker is created and its persisted state stays safe.
        jobs = [{**job, "status": "editing"} if job["id"] == "studio-synthetic-03" and job["status"] == "queued"
                else job for job in state["jobs"]]
        return {**state, "settings": profile, "active": False, "studio_fixture": True,
                "jobs": jobs,
                "daily_publish": self.store.daily_publish_status(profile),
                "stage": "Synthetische Testansicht · keine laufenden Worker",
                "publish_stage": "Entwicklungsmodus · Uploads gesperrt",
                "next_publish": None, "publish_batch": None, "youtube_connected": False}

    engine_snapshot._synthetic_studio = True
    Engine.snapshot = engine_snapshot
    studio.snapshot = studio_fixture_snapshot
    from .insights import InsightsService
    original_insights = InsightsService.snapshot

    def insights_snapshot(self, state, account_state):
        data = original_insights(self, state, account_state)
        return insights_fixture_snapshot(data)

    InsightsService.snapshot = insights_snapshot


def insights_fixture_snapshot(data):
    """Explicit fake observations only; never credentials or external video IDs."""
    from .environment import DEVELOPMENT
    if not DEVELOPMENT:
        raise RuntimeError("Synthetische Statistiken benötigen den Entwicklungsmodus.")
    data = deepcopy(data)
    now = data['generated_at']
    for channel in data['channels']:
        channel['stats'] = {'views': 28400, 'subscribers': 160, 'video_count': 18,
                            'observed_at': now - 60, 'availability': 'available',
                            'stale': False, 'hidden_subscribers': False}
        channel['analytics'] = {'connected': True, 'state': 'synthetic', 'periods': {}}
        for period in ('7', '28', '90', 'all'):
            channel['analytics']['periods'][period] = {
                'channel_id': channel['id'], 'start_date': '2026-11-12', 'end_date': '2026-12-09',
                'timezone': 'America/Los_Angeles', 'observed_at': now - 60,
                'summary': {'views': 12000, 'subscribersGained': 24, 'estimatedMinutesWatched': 1700},
                'coverage': {'requested_videos': 2, 'returned_videos': 2, 'complete': True},
                'daily': [], 'stale': False, 'synthetic': True}
    for index, video in enumerate(data['videos']):
        if video['status'] not in {'published', 'uploaded_private'}:
            continue
        value = 1800 + index * 710
        video.update(counts_toward_totals=True, synthetic=True)
        video['stats'] = {'views': value, 'likes': 31 + index, 'comments': 4,
                          'availability': 'public', 'observed_at': now - 60,
                          'stale': False, 'source': 'synthetic', 'ownership_verified': True}
        video['checkpoint_24h'] = {'views': value // 2, 'age_seconds': 86430,
                                  'availability': 'public', 'observed_at': now - 3600}
        video['analytics'] = {period: {'views': value // 2, 'likes': 18, 'comments': 2,
                                      'subscribersGained': 3, 'subscribersLost': 0}
                              for period in ('7', '28', '90', 'all')}
    data['synthetic'] = True
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", help="Leeres oder bereits als Entwicklung markiertes Verzeichnis")
    parser.add_argument("--port", type=int, default=8769)
    parser.add_argument("--with-video", action="store_true", help="FFmpeg erzeugt vier Sekunden Farbmuster mit Testton")
    parser.add_argument("--studio-fixture", action="store_true", help="Zwölf synthetische Studio-Jobs und zwei unverbindliche Demo-Kanalansichten")
    parser.add_argument("--seed-only", action="store_true")
    args = parser.parse_args()
    os.environ["CLIPMAC_DEV"] = "1"
    if args.data_dir:
        os.environ["CLIPMAC_DATA_DIR"] = args.data_dir
    from .environment import RUNTIME
    (seed_studio if args.studio_fixture else seed)(args.with_video)
    print(f"Entwicklungsmodus · synthetische Daten · Uploads gesperrt\nDaten: {RUNTIME}", flush=True)
    if not args.seed_only:
        if args.studio_fixture:
            install_studio_fixture()
        from .server import serve
        print(f"Dashboard: http://127.0.0.1:{args.port}", flush=True)
        serve(args.port)


if __name__ == "__main__":
    main()
