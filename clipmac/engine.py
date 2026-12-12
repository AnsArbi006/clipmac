import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .state import RUNTIME, Store, secrets, select_clips, settings
from . import media, publisher, profiles
from .environment import DEVELOPMENT, require_live


class Engine:
    def __init__(self, store=None):
        self.store = store or Store()
        self.store.recover()
        for job in self.store.rows("upload_unknown"):
            receipt = RUNTIME / "clips" / job["id"] / "youtube_receipt.json"
            if receipt.is_file():
                saved = json.loads(receipt.read_text())
                self.store.update(job["id"], saved.get("status", "published"), youtube_id=saved["video_id"], published=saved["published"], error="")
        self.active = threading.Event()
        self.shutdown = threading.Event()
        self.last_scan = 0
        self.scan_requested = threading.Event()
        self.stage = "Pausiert"
        self.publish_stage = ""
        self.lock = threading.Lock()
        self.auth_lock = threading.Lock()
        self.worker_errors = {}
        self.last_reconcile = 0
        self.scan_times = {}
        self.reconcile_times = {}
        self.channel_errors = {}
        self.process_cursor = 0
        self.publish_cursor = 0

    def launch(self):
        if DEVELOPMENT:
            return
        self.restore_publishing_plan()
        for name, work in (("Suche/Schnitt", self._process_loop), ("Upload", self._publish_loop),
                           ("Feedback", self._feedback_loop), ("Statistik", self._performance_loop)):
            threading.Thread(target=self._supervise, args=(name, work), daemon=True).start()

    def _supervise(self, name, work):
        while not self.shutdown.is_set():
            try:
                with self.store.db() as db:
                    db.execute("SELECT 1").fetchone()
                self.worker_errors.pop(name, None)
                work()
                if not self.shutdown.is_set():
                    raise RuntimeError("Hintergrundprozess unerwartet beendet")
            except Exception as exc:
                self.worker_errors[name] = type(exc).__name__
                try:
                    self.store.log(f"{name} unterbrochen ({type(exc).__name__}); neuer Versuch in 15 Sekunden.")
                except Exception:
                    pass  # A broken logging DB must not kill the recovery worker.
                self.shutdown.wait(15)

    def _performance_loop(self):
        if DEVELOPMENT:
            return
        from .learning import collect_performance
        while not self.shutdown.is_set():
            for job in self.store.rows():
                if job["result"].get("file"):
                    self.store.capture_learning_context(job)
            schedule = {r["clip_id"]: r for r in self.store.performance_sync_rows()}
            for cfg in profiles.configs():
                owner = cfg["channel_id"]
                due = [j for j in self.store.rows("published") if j["youtube_id"] and j["published"]
                       and j.get("target_channel_id", "") in ("", owner)
                       and schedule.get(j["id"], {}).get("next_check", 0) <= time.time()]
                if due:
                    try:
                        with self.auth_lock:
                            service = publisher.service_for_channel(owner)
                            collect_performance(self.store, service, owner, time.time())
                    except Exception:
                        for job in due:
                            self.store.defer_performance(job["id"], time.time() + 900,
                                "YouTube-Zahlen nicht erreichbar. Verbindung wird in 15 Minuten erneut geprüft.")
            self.shutdown.wait(60)

    def report_problem(self, clip_id, note, position=None):
        job = self.store.get(clip_id)
        cfg = profiles.config_for(job.get("target_channel_id")) if job else None
        report_id = self.store.add_report(clip_id, note, position, cfg or settings())
        self.store.log(f"Problem gemeldet: {clip_id}. Prüffall wird lokal vorbereitet.")
        return report_id

    def _feedback_loop(self):
        from .feedback import prepare_case
        while not self.shutdown.is_set():
            for report in self.store.report_rows():
                if report["evidence_state"] != "pending":
                    continue
                job = self.store.get(report["clip_id"])
                if job and job["status"] in {"downloading", "editing"}:
                    continue
                try:
                    analysis = prepare_case(report, RUNTIME)
                    self.store.report_evidence(report["id"], analysis)
                except Exception as exc:
                    self.store.report_evidence(report["id"], error=str(exc)[:500])
            self.shutdown.wait(2)

    def start(self):
        require_live("Automatische Veröffentlichung")
        from . import publishing_plan
        if publishing_plan.installed(self.store):
            return self.start_publishing_plan()
        configs = profiles.configs()
        creds = secrets()
        if any(c.get("streamers") for c in configs) and (not creds.get("client_id") or not creds.get("client_secret")):
            raise ValueError("Bitte zuerst den Twitch-Zugang eintragen.")
        for cfg in configs:
            self.hold_ineligible(cfg)
        self.active.set()
        self.scan_requested.set()
        self.store.log("Automatik gestartet. Clips werden lokal vorbereitet; Upload nur mit verbundenem YouTube-Kanal.")

    def pause(self, *, persist=True):
        self.active.clear()
        if persist:
            from .publishing_plan import pause
            pause(self.store)
        self.store.log("Automatik pausiert. Ein bereits laufender Schnitt oder Upload wird noch abgeschlossen.")

    def restore_publishing_plan(self):
        # Only launch(), never an offline Engine helper, restores explicit intent.
        from .publishing_plan import refresh
        plan = refresh(self.store, recovering=True)
        if plan and plan['enabled']:
            self.active.set()
            self.stage = "Gespeicherter Veröffentlichungsplan aktiv"

    def start_publishing_plan(self):
        require_live("Geplante Veröffentlichung")
        from . import publishing_plan
        plan = publishing_plan.installed(self.store)
        cfg = profiles.config_for(plan['channel_id']) if plan else None
        if not cfg:
            raise ValueError("Kein Veröffentlichungsplan mit verbundenem Zielprofil vorhanden.")
        result = publishing_plan.start(self.store, cfg)
        self.active.set()
        self.stage = "Veröffentlichungsplan aktiv"
        self.store.log("Gespeicherter Veröffentlichungsplan gestartet; nur ausgewählte Clips, keine Sammelnachholung.")
        return result

    def process_planned(self):
        from . import publishing_plan
        plan = publishing_plan.refresh(self.store)
        if not plan or not plan['enabled']:
            self.active.clear()
            self.stage = "Veröffentlichungsplan pausiert oder abgeschlossen"
            return
        cfg = profiles.config_for(plan['channel_id'])
        if not cfg or not cfg.get('enabled', True) or not cfg.get('publish_enabled'):
            self.stage = "Plan wartet auf aktiviertes Zielprofil"
            return
        publishing_plan.bind_ready(self.store, cfg)
        job = publishing_plan.prepare_one(self.store, cfg)
        if job:
            try:
                self.process_one(job, cfg)
            finally:
                publishing_plan.finish_preparation(self.store, job['id'])
            publishing_plan.bind_ready(self.store, cfg)
        else:
            self.stage = "Veröffentlichungsplan: warte auf nächsten Termin"
        plan = publishing_plan.refresh(self.store)
        if plan and not plan['enabled']:
            self.active.clear()

    def discover(self, top_per_streamer=None, cfg=None):
        require_live("Twitch-Abfrage")
        from twitch_api import TwitchApiClient
        from .content_policy import adaptive_search_enabled
        explicit = cfg is not None
        cfg = cfg or settings()
        limit = cfg["top_per_streamer"] if top_per_streamer is None else top_per_streamer
        if not isinstance(limit, int) or not 1 <= limit <= 20:
            raise ValueError("Pro Kanal sind 1–20 Top-Clips möglich.")
        if adaptive_search_enabled(cfg):
            if cfg.get('streamer_daily_limits'):
                return self._discover_balanced(cfg, limit, explicit)
            return self._discover_adaptive(cfg, limit, explicit)
        creds = secrets()
        client = TwitchApiClient(creds["client_id"], creds["client_secret"])
        broadcasters = client.resolve_broadcasters(cfg["streamers"])
        end = datetime.now(timezone.utc)
        start = end - timedelta(hours=cfg["lookback_hours"])
        from .content_policy import ranked_pool
        all_clips, summary = [], {}
        for login in cfg["streamers"]:
            if not self.active.is_set():
                break
            if login not in broadcasters:
                self.store.log(f"Twitch-Kanal nicht gefunden: {login}")
                continue
            clips = client.get_clips_for_broadcaster(broadcasters[login], start, end)
            for clip in clips:
                clip["streamer_login"] = login
            all_clips.extend(clips)
            summary[login] = {"found": len(clips)}
        # Rank only matching categories, across channels when global is selected.
        # Keep already-known clips in this top pool so repeated polls do not drain
        # the rest of the window one batch at a time.
        pool = ranked_pool(all_clips, cfg, limit, end)
        known = self.store.known_clips()
        selected = select_clips(pool, known, max(1, len(pool)), start, end)
        game_ids = sorted({c.get("game_id") for c in selected if c.get("game_id")})
        games = {}
        if game_ids:
            games = {g["id"]: g["name"] for g in client._helix_get("/games", [("id", g) for g in game_ids]).get("data", [])}
        added = 0
        for clip in selected:
            clip["game_name"] = games.get(clip.get("game_id"), "")
            if not explicit and settings().get("channel_id", "") != cfg.get("channel_id", ""):
                break
            added += self.store.add(clip, target_channel_id=cfg.get("channel_id", ""))
        for login in summary:
            summary[login]["matching"] = sum(c["streamer_login"] == login and
                (not cfg.get("required_game_id") or c.get("game_id") == cfg["required_game_id"])
                for c in all_clips)
            summary[login]["top_ids"] = [c["id"] for c in pool if c["streamer_login"] == login]
        scope = "insgesamt" if cfg.get("selection_scope") == "global" else "je Kanal"
        self.store.log(f"Letzte {cfg['lookback_hours']} Stunden, {cfg.get('required_game_name') or 'alle Kategorien'}, Top {limit} {scope}: {len(pool)} passende Top-Clips, {added} neu.")
        return {"start": start.isoformat(), "end": end.isoformat(), "limit": limit,
                "scope": scope, "channels": summary, "added": added}

    def _discovery_backlog(self, cfg):
        """Only this target's unfinished work blocks adaptive replenishment."""
        statuses = {"queued", "downloading", "editing", "ready", "uploading", "upload_unknown"}
        owner = cfg.get("channel_id", "")
        return [j for j in self.store.rows() if j["status"] in statuses
                and (j.get("target_channel_id") or "") in ("", owner)
                and (not cfg.get('streamer_daily_limits')
                     or j['clip'].get('streamer_login', '').lower() in cfg['streamers'])]

    def _discover_balanced(self, cfg, limit, explicit):
        """An existing queue for one source must not starve the other source."""
        result = {'added': 0, 'reason': 'balanced', 'channels': {}, 'sources': {}}
        for login in cfg['streamers']:
            if not self.active.is_set():
                break
            source_cfg = {**cfg, 'streamers': [login], 'selection_scope': 'per_streamer'}
            quota = cfg['streamer_daily_limits'].get(login, 0)
            if quota <= 0:
                continue
            source = self._discover_adaptive(source_cfg, min(limit, quota), explicit)
            result['added'] += source['added']
            result['channels'].update(source.get('channels', {}))
            result['sources'][login] = source
        return result

    def _discover_adaptive(self, cfg, limit, explicit):
        from twitch_api import TwitchApiClient
        from .content_policy import discovery_windows, ranked_pool

        windows = discovery_windows(cfg)
        end = datetime.now(timezone.utc)
        scope = "insgesamt" if cfg.get("selection_scope") == "global" else "je Kanal"
        label = cfg.get("channel_title") or cfg.get("channel_id") or "Kanal"
        summary = {"start": (end - timedelta(hours=windows[0])).isoformat(),
                   "end": end.isoformat(), "limit": limit, "scope": scope,
                   "channels": {}, "added": 0, "search_windows": [],
                   "search_horizon_hours": None, "reason": "exhausted"}
        backlog = self._discovery_backlog(cfg)
        if backlog:
            self.store.log(f"Adaptive Suche {label}: {len(backlog)} offene Aufträge; keine neue Suche oder Erweiterung.")
            return {**summary, "reason": "backlog", "backlog": len(backlog)}
        if not self.active.is_set():
            return {**summary, "reason": "paused"}
        creds = secrets()
        client = TwitchApiClient(creds["client_id"], creds["client_secret"])
        broadcasters = client.resolve_broadcasters(cfg["streamers"])
        for hours in windows:
            if not self.active.is_set():
                return {**summary, "reason": "paused"}
            start = end - timedelta(hours=hours)
            window_cfg = {**cfg, "lookback_hours": hours}
            all_clips, channels = {}, {}
            for login in cfg["streamers"]:
                if not self.active.is_set():
                    return {**summary, "reason": "paused"}
                if login not in broadcasters:
                    self.store.log(f"Twitch-Kanal nicht gefunden: {login}")
                    continue
                clips = client.get_clips_for_broadcaster(broadcasters[login], start, end)
                channels[login] = {"found": len(clips)}
                for source in clips:
                    clip = {**source, "streamer_login": login}
                    # These local fields are never trusted from an API response.
                    clip.pop("discovery_lookback_hours", None)
                    clip.pop("source_kind", None)
                    all_clips.setdefault(clip["id"], clip)
            eligible = ranked_pool(list(all_clips.values()), window_cfg, max(1, len(all_clips)), end)
            unseen = select_clips(eligible, self.store.known_clips(), max(1, len(eligible)), start, end)
            # Deduplicate and reject VOD overlap before spending any top slots.
            selected = ranked_pool(unseen, window_cfg, limit, end)
            for login in channels:
                channels[login].update(matching=sum(c["streamer_login"] == login for c in eligible),
                    top_ids=[c["id"] for c in selected if c["streamer_login"] == login])
            summary["search_windows"].append(hours)
            summary.update(start=start.isoformat(), channels=channels)
            self.store.log(f"Adaptive Suche {label}: letzte {hours} Stunden, {len(eligible)} passende Clips, "
                           f"{len(unseen)} unbekannt ohne Überlappung, {len(selected)} ausgewählt.")
            if not selected:
                continue
            game_ids = sorted({c.get("game_id") for c in selected if c.get("game_id")})
            games = {}
            if game_ids:
                games = {g["id"]: g["name"] for g in client._helix_get("/games", [("id", g) for g in game_ids]).get("data", [])}
            # A manual import or another caller may have queued work during I/O.
            backlog = self._discovery_backlog(cfg)
            if backlog:
                self.store.log(f"Adaptive Suche {label}: inzwischen {len(backlog)} offene Aufträge; Auswahl nicht hinzugefügt.")
                return {**summary, "reason": "backlog", "backlog": len(backlog)}
            if not self.active.is_set():
                return {**summary, "reason": "paused"}
            for clip in selected:
                if not explicit and settings().get("channel_id", "") != cfg.get("channel_id", ""):
                    return {**summary, "reason": "channel_changed"}
                clip.update(game_name=games.get(clip.get("game_id"), ""), discovery_lookback_hours=hours)
                summary["added"] += self.store.add(clip, target_channel_id=cfg.get("channel_id", ""))
            summary.update(search_horizon_hours=hours, reason="selected")
            self.store.log(f"Adaptive Suche {label}: Top {limit} {scope} aus {hours} Stunden, {summary['added']} neu.")
            return summary
        self.store.log(f"Adaptive Suche {label}: bis {windows[-1]} Stunden keine geeigneten unbekannten Clips gefunden.")
        return summary

    def hold_ineligible(self, cfg=None):
        from .content_policy import facecam_reason, rejection_reason
        cfg = cfg or settings()
        for job in self.store.rows():
            if (job.get("target_channel_id") or "") not in ("", cfg.get("channel_id", "")):
                continue
            if job["status"] not in {"queued", "ready", "failed"}:
                continue
            reason = rejection_reason(job["clip"], cfg)
            imported = job["clip"].get("source_kind") == "manual_import" and job["result"].get("imported_final") is True
            if not reason and job["status"] == "ready" and not imported:
                reason = facecam_reason(job["result"].get("render"), cfg)
            if reason and self.store.transition(job["id"], job["status"], "policy_blocked"):
                self.store.update(job["id"], "policy_blocked", error=reason)

    def process_one(self, job, cfg=None):
        explicit = cfg is not None
        cfg = cfg or settings()
        if (job.get("target_channel_id") or "") not in ("", cfg.get("channel_id", "")):
            return
        from .content_policy import facecam_reason, rejection_reason
        with self.auth_lock:
            # A profile may have been tightened since the worker selected it.
            if explicit:
                fresh_cfg = profiles.config_for(cfg.get("channel_id"))
                if not fresh_cfg or not fresh_cfg.get("enabled", True) or fresh_cfg.get("channel_id") != cfg.get("channel_id"):
                    return
                cfg = fresh_cfg
            reason = rejection_reason(job["clip"], cfg)
            if reason:
                if self.store.transition(job["id"], "queued", "policy_blocked"):
                    self.store.update(job["id"], "policy_blocked", error=reason)
                return
            if not self.store.transition(job["id"], "queued", "downloading"):
                return
        clip = job["clip"]
        directory = RUNTIME / "clips" / clip["id"]
        directory.mkdir(parents=True, exist_ok=True)
        self.stage = f"Verarbeite {clip['broadcaster_name']}: {clip.get('title', '')}"
        self.store.update(job["id"], "downloading", error="", attempts=job["attempts"] + 1)
        try:
            source = media.download(clip, directory)
            self.store.update(job["id"], "editing")
            def progress(message):
                self.stage = message
                self.store.log(message)
            result = profiles.apply_metadata(media.process(source, directory, clip, cfg, progress), cfg, clip)
            self.store.update(job["id"], "ready", result=result)
            self.store.log(f"Short fertig: {result['metadata']['title']}")
        except Exception as exc:
            self.store.update(job["id"], "failed", error=str(exc)[:3000])
            self.store.log(f"Clip {clip['id']} fehlgeschlagen: {str(exc)[:400]}")

    def process_cycle(self):
        from .publishing_plan import installed
        if installed(self.store):
            return self.process_planned()
        configs = profiles.configs()
        if not configs:
            self.stage = "Kein Kanalprofil aktiviert"
            return
        if self.scan_requested.is_set():
            self.scan_requested.clear()
            self.scan_times.clear()
        cfg = configs[self.process_cursor % len(configs)]
        self.process_cursor += 1
        owner = cfg["channel_id"]
        if cfg.get("streamers") and time.time() - self.scan_times.get(owner, 0) >= cfg["poll_minutes"] * 60:
            self.stage = f"Suche Clips: {cfg['channel_title']}"
            try:
                self.discover(cfg=cfg)
                self.channel_errors.pop(owner + ":discovery", None)
            except Exception as exc:
                self.channel_errors[owner + ":discovery"] = str(exc)[:300]
                self.store.log(f"Clip-Suche {cfg['channel_title']} fehlgeschlagen: {str(exc)[:300]}")
            self.scan_times[owner] = self.last_scan = time.time()
        if not self.active.is_set():
            return
        self.hold_ineligible(cfg)
        if cfg.get('automatic_quality') is True:
            # Recheck existing unpublished ready files through the same serial
            # processing worker. User reports and publication receipts remain holds.
            from .quality_gate import rejection_reason as quality_reason
            held={r['clip_id'] for r in self.store.report_rows() if r['status']=='open'}
            for existing in self.store.rows('ready'):
                if ((existing.get('target_channel_id') or '') not in ('',owner)
                        or existing['id'] in held or existing.get('youtube_id')):
                    continue
                if quality_reason(existing['clip'],existing['result'],cfg,verify_file=True):
                    if self.store.transition(existing['id'],'ready','queued'):
                        self.store.log('Vorhandener unveröffentlichter Clip wird automatisch auf Schnittqualität geprüft.')
                    break
        jobs = [j for j in self.store.rows("queued") if (j.get("target_channel_id") or "") in ("", owner)]
        if cfg.get('streamer_daily_limits') and jobs:
            from .daily_limit import streamer_priority
            daily = self.store.daily_publish_status(cfg)
            ready = [j for j in self.store.rows('ready')
                     if (j.get('target_channel_id') or '') in ('', owner)]
            # Prepare the source with fewer completed uploads/ready renders first.
            jobs.sort(key=lambda j: (
                daily.get('streamers', {}).get(j['clip'].get('streamer_login', ''), {}).get('blocked', False),
                sum(r['clip'].get('streamer_login') == j['clip'].get('streamer_login') for r in ready),
                streamer_priority(daily, j['clip'].get('streamer_login', ''))))
        if jobs:
            self.process_one(jobs[0], cfg)
        else:
            self.stage = f"Warte auf neue Clips: {cfg['channel_title']}"

    def _process_loop(self):
        while not self.shutdown.is_set():
            if not self.active.wait(1):
                self.stage = "Pausiert"
                continue
            self.process_cycle()
            self.shutdown.wait(2)

    def publish_one(self, cfg=None):
        explicit = cfg is not None
        cfg = cfg or settings()
        if not self.active.is_set() or not cfg.get("enabled", True) or not cfg["publish_enabled"] or not cfg["channel_id"]:
            return
        from .publishing_plan import installed
        if not installed(self.store):
            self.hold_ineligible(cfg)
        job = self.store.ready_to_publish(time.time(), cfg["publish_interval_minutes"], cfg)
        if not job:
            return
        if (job.get("target_channel_id") or "") not in ("", cfg["channel_id"]):
            return
        from .telegram_review import approved
        desired = cfg.get("made_for_kids", False) is True
        if job["result"].get("metadata", {}).get("made_for_kids") is not desired:
            result = {**job["result"], "metadata": {**job["result"].get("metadata", {}), "made_for_kids": desired}}
            if not self.store.update(job["id"], "ready", expected_status="ready", result=result):
                return
            job["result"] = result
        if not approved(job["result"], self.store):
            return
        video = Path(job["result"].get("file", ""))
        if not video.is_file():
            if job.get("clip", {}).get("source_kind") == "manual_import":
                if self.store.transition(job["id"], "ready", "failed"):
                    self.store.update(job["id"], "failed", error="Importdatei fehlt. Bitte das Video erneut importieren; kein Twitch-Download möglich.")
                return
            if self.store.transition(job["id"], "ready", "queued"):
                self.store.update(job["id"], "queued", expected_status="queued", result={}, error="Lokale Videodatei fehlt; Clip wird neu verarbeitet.")
                self.store.log("Fehlende Videodatei: erneute Verarbeitung statt Upload gestartet.")
            return
        with video.open("rb") as check:
            if not check.read(1):
                raise RuntimeError("Lokale Videodatei ist leer; Upload angehalten.")
        from .quality_gate import rejection_reason as quality_reason
        quality_error=quality_reason(job['clip'],job['result'],cfg,verify_file=True)
        if quality_error:
            # Processing, not the uploader, owns inference and repair. Keep a
            # visible reason while that serial worker picks up this ready job.
            self.store.update(job['id'],'ready',expected_status='ready',error=quality_error)
            return
        # Keep profile/account mutation serialized through the upload claim.
        with self.auth_lock:
            service = publisher.service_for_channel(cfg["channel_id"])
            fresh_cfg = profiles.config_for(cfg["channel_id"]) if explicit else settings()
            if not self.active.is_set() or not fresh_cfg or not fresh_cfg.get("enabled", True) or fresh_cfg.get("channel_id") != cfg["channel_id"] or not fresh_cfg.get("publish_enabled", True):
                return
            cfg = fresh_cfg
            quality_error=quality_reason(job['clip'],job['result'],cfg,verify_file=True)
            if quality_error:
                self.store.update(job['id'],'ready',expected_status='ready',error=quality_error)
                return
            from .content_policy import facecam_reason, rejection_reason
            imported = job["clip"].get("source_kind") == "manual_import" and job["result"].get("imported_final") is True
            reason = rejection_reason(job["clip"], cfg) or ("" if imported else facecam_reason(job["result"].get("render"), cfg))
            if reason:
                if self.store.transition(job["id"], "ready", "policy_blocked"):
                    self.store.update(job["id"], "policy_blocked", error=reason)
                return
            desired = cfg.get("made_for_kids", False) is True
            if job["result"]["metadata"].get("made_for_kids") is not desired:
                result = {**job["result"], "metadata": {**job["result"]["metadata"], "made_for_kids": desired}}
                if not self.store.update(job["id"], "ready", expected_status="ready", result=result):
                    return
                job["result"] = result
            if not approved(job["result"], self.store):
                return
            if not self.store.transition(job["id"], "ready", "uploading", cfg=cfg):
                return
        self.publish_stage = f"Veröffentliche: {job['result']['metadata']['title']}"
        try:
            uploaded = publisher.upload(service, job["result"])
            video_id = uploaded["id"]
            status = "published" if uploaded["privacy"] == "public" else "uploaded_private"
            published = time.time()
            # A receipt survives a process crash between the network response and DB commit.
            from .state import atomic_json
            atomic_json(RUNTIME / "clips" / job["id"] / "youtube_receipt.json",
                        {"video_id": video_id, "published": published, "channel_id": cfg["channel_id"], "status": status})
            self.store.update(job["id"], status, youtube_id=video_id, published=published, error="")
            if status == "published":
                self.store.log(f"Auf {cfg['channel_title']} veröffentlicht: https://youtu.be/{video_id}")
            else:
                self.store.log(f"YouTube meldet Sichtbarkeit {uploaded['privacy']}: https://youtu.be/{video_id} – bitte in Studio prüfen.")
        except publisher.UploadProjectQuotaReached as exc:
            self.store.defer_uploads(time.time() + 24 * 60 * 60)
            self.store.reject_upload(job["id"], str(exc))
            self.store.log("Google-API-Uploadkontingent ausgeschöpft. Neuer Versuch frühestens in 24 Stunden; das Clip-Alter wird davor erneut geprüft.")
        except publisher.UploadLimitReached as exc:
            # An explicit rejection is safe to retry after YouTube's waiting period.
            retry_at = time.time() + 24 * 60 * 60
            self.store.defer_uploads(retry_at, cfg["channel_id"])
            self.store.reject_upload(job["id"], str(exc))
            self.store.log("YouTube-Tageslimit erreicht. Fertige Clips bleiben gespeichert; Uploads werden in 24 Stunden erneut versucht.")
        except Exception as exc:
            self.store.update(job["id"], "upload_unknown", error=str(exc)[:3000])
            self.store.log("Upload-Ergebnis unklar. Veröffentlichung angehalten; bitte YouTube Studio prüfen.")
        finally:
            self.publish_stage = ""

    def reconcile_unknown_uploads(self, cfg=None):
        explicit = cfg is not None
        cfg = cfg or settings()
        owner = cfg["channel_id"]
        unknown = [j for j in self.store.rows("upload_unknown") if (j.get("target_channel_id") or owner) == owner]
        if not unknown:
            return
        self.channel_errors[owner + ":upload"] = "Unklarer Upload; vorhandene YouTube-Videos werden geprüft."
        last = self.reconcile_times.get(owner, 0) if explicit else self.last_reconcile
        if time.time() - last < 300:
            return
        self.reconcile_times[owner] = self.last_reconcile = time.time()
        with self.auth_lock:
            service = publisher.service_for_channel(owner)
            for job in unknown:
                match = publisher.find_confirmed_upload(service, job)
                if not match:
                    self.channel_errors[owner + ":upload"] = "Kein eindeutig zuordenbarer Empfang. Automatische Prüfung alle 5 Minuten."
                    continue
                status = "published" if match["privacy"] == "public" else "uploaded_private"
                from .state import atomic_json
                atomic_json(RUNTIME / "clips" / job["id"] / "youtube_receipt.json",
                            {"video_id": match["id"], "published": match["published"], "channel_id": owner, "status": status})
                self.store.update(job["id"], status, youtube_id=match["id"], published=match["published"], error="")
                self.store.log(f"Vorhandenen YouTube-Upload automatisch bestätigt: {match['id']}")
        if not any((j.get("target_channel_id") or owner) == owner for j in self.store.rows("upload_unknown")):
            self.channel_errors.pop(owner + ":upload", None)

    def publish_cycle(self):
        from . import publishing_plan
        plan = publishing_plan.refresh(self.store)
        if plan:
            if not plan['enabled'] or not self.active.is_set():
                if not plan['enabled']:
                    self.active.clear()
                return
            cfg = profiles.config_for(plan['channel_id'])
            configs = [cfg] if cfg and cfg.get('enabled', True) and cfg.get('publish_enabled') else []
            if configs:
                publishing_plan.bind_ready(self.store, cfg)
        else:
            configs = profiles.configs()
        if not self.active.is_set() or not configs:
            return
        offset = self.publish_cursor % len(configs)
        self.publish_cursor += 1
        for cfg in configs[offset:] + configs[:offset]:
            owner = cfg["channel_id"]
            try:
                self.reconcile_unknown_uploads(cfg)
                self.publish_one(cfg)
                if not any((j.get("target_channel_id") or owner) == owner for j in self.store.rows("upload_unknown")):
                    self.channel_errors.pop(owner + ":upload", None)
            except Exception as exc:
                self.channel_errors[owner + ":upload"] = str(exc)[:300]
                self.store.log(f"YouTube {cfg['channel_title']} nicht bereit: {str(exc)[:300]}")

    def _publish_loop(self):
        while not self.shutdown.is_set():
            self.publish_cycle()
            self.shutdown.wait(5)

    def retry(self, clip_id):
        job = self.store.get(clip_id)
        if not job or job["status"] != "failed":
            raise ValueError("Nur fehlgeschlagene Jobs können erneut geprüft werden.")
        if job["clip"].get("source_kind") == "manual_import":
            from .imports import probe_import, _video_details
            file = Path(job["result"].get("file", ""))
            managed = RUNTIME / "clips" / clip_id / "final.mp4"
            if (job["result"].get("imported_final") is not True or file.is_symlink()
                    or managed.parent.is_symlink() or file.absolute() != managed.absolute()
                    or not file.is_file()):
                raise ValueError("Die fertige Importdatei fehlt oder ist ungültig. Bitte das Video erneut importieren.")
            try:
                details = _video_details(probe_import(file))
            except Exception as exc:
                raise ValueError("Die Importdatei konnte nicht als fertiges MP4 bestätigt werden. Bitte erneut importieren.") from exc
            result = {**job["result"], "render": details}
            with self.store.db() as db:
                changed = db.execute("UPDATE jobs SET status='ready',result=?,error='',updated=? WHERE id=? AND status='failed'",
                    (json.dumps(result, ensure_ascii=False), time.time(), clip_id)).rowcount
            if not changed:
                raise ValueError("Der Jobstatus hat sich geändert. Bitte die Ansicht aktualisieren.")
            return
        self.store.update(clip_id, "queued", error="")

    def skip(self, clip_id):
        job = self.store.get(clip_id)
        if not job or job["status"] not in {"queued", "failed", "ready"}:
            raise ValueError("Ein laufender oder veröffentlichter Clip kann nicht übersprungen werden.")
        if not self.store.transition(clip_id, job["status"], "skipped"):
            raise ValueError("Der Clip wird inzwischen verarbeitet. Bitte den aktuellen Status prüfen.")

    def reconcile(self, clip_id, video_id):
        import re
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise ValueError("Bitte die 11-stellige YouTube-Video-ID angeben.")
        job = self.store.get(clip_id)
        if not job or job["status"] != "upload_unknown":
            raise ValueError("Dieser Clip hat keinen unklaren Upload.")
        self.store.update(clip_id, "published", youtube_id=video_id, published=time.time(), error="")
        self.store.log(f"Vorhandenen Upload für {clip_id} übernommen. Weitere Uploads folgen dem eingestellten Abstand.")

    def snapshot(self):
        selected = settings()
        cfg = profiles.config_for(selected.get("channel_id")) or selected
        from .scheduling import batch_snapshot
        from .publishing_plan import snapshot as plan_snapshot
        from .learning import dashboard_learning
        reports = [{k: v for k, v in report.items() if k != "snapshot"} for report in self.store.report_rows()]
        return {"settings": cfg, "active": self.active.is_set(), "stage": self.stage,
                "publishing_plan": plan_snapshot(self.store),
                "reports": reports, "worker_errors": dict(self.worker_errors), "channel_errors": dict(self.channel_errors), "scan_times": dict(self.scan_times),
                "learning": dashboard_learning(self.store),
                "publish_stage": self.publish_stage, "last_scan": self.last_scan,
                "upload_blocked_until": self.store.upload_blocked_until(),
                "next_publish": self.store.next_publish(time.time(), cfg["publish_interval_minutes"], cfg),
                "daily_publish": self.store.daily_publish_status(cfg),
                "publish_batch": batch_snapshot(self.store, cfg),
                "twitch_connected": bool(secrets().get("client_id") and secrets().get("client_secret")),
                "youtube_client": publisher.CLIENT.exists(), "youtube_connected": publisher.TOKEN.exists() and bool(cfg["channel_id"]),
                "jobs": self.store.rows(), "events": self.store.event_rows()}
