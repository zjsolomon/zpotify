"""Tests for startup staging: local zpotify session vs Spotify history."""

from __future__ import annotations

import io
import time

import pytest

from zpotify import config as cfg
from zpotify.auth import Auth
from zpotify.models import Device, PlaybackState, Track
from zpotify.term.screen import Screen
from zpotify.ui.app import App, choose_stage

TRACK = Track("t1", "spotify:track:t1", "Time", ("Hans Zimmer",), "Inception", 275000,
              album_uri="spotify:album:inception")
QUEUED = Track("t2", "spotify:track:t2", "Strobe", ("deadmau5",), "x", 634000)


def local_session(saved_at: float, context: str | None = None) -> dict:
    return {"saved_at": saved_at, "track": TRACK.to_dict(),
            "progress_ms": 61000, "context_uri": context,
            "up_next": [QUEUED.to_dict()]}


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setattr(cfg, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(cfg, "CONFIG_FILE", tmp_path / "config.json")
    monkeypatch.setattr(cfg, "TOKENS_FILE", tmp_path / "tokens.json")
    monkeypatch.setattr(cfg, "SESSION_FILE", tmp_path / "session.json")
    config = cfg.Config(client_id="x" * 32)
    a = App(config, Auth(config))
    a.screen = Screen(out=io.StringIO(), size=(102, 27))
    a.device_id = "dev1"
    return a


# -- choosing what to stage ----------------------------------------------------

def test_newer_local_session_beats_history() -> None:
    remote = (QUEUED, 1000.0)
    picked = choose_stage(local_session(saved_at=2000.0), remote)
    assert picked is not None and picked["kind"] == "local"
    assert picked["track"]["id"] == "t1"
    assert picked["up_next"][0]["id"] == "t2"


def test_newer_history_beats_stale_local() -> None:
    remote = (QUEUED, 5000.0)
    picked = choose_stage(local_session(saved_at=1000.0), remote)
    assert picked is not None and picked["kind"] == "remote"
    assert picked["track"]["id"] == "t2"
    assert picked["up_next"] == []


def test_tie_goes_to_local_and_missing_sides_degrade() -> None:
    assert choose_stage(local_session(3000.0), (QUEUED, 3000.0))["kind"] == "local"
    assert choose_stage(None, (QUEUED, 1.0))["kind"] == "remote"
    assert choose_stage(local_session(1.0), None)["kind"] == "local"
    assert choose_stage(None, None) is None


# -- staging behavior -----------------------------------------------------------

def test_stage_restores_track_progress_and_up_next(app) -> None:
    app._on_stage({"kind": "local", **local_session(9e9)}, None)
    assert app._staged
    assert app.playback.track.id == "t1"
    assert app.playback.progress_ms == 61000    # position kept for display
    assert [t.id for t in app.up_next] == ["t2"]  # queue restored on screen
    app._on_playback(None, None)                # empty polls don't clear it
    assert app.playback is not None and app.playback.track.id == "t1"


def test_space_restores_context_session(app, monkeypatch) -> None:
    app._on_stage({"kind": "local",
                   **local_session(9e9, context="spotify:playlist:p1")}, None)
    calls = {}
    monkeypatch.setattr(app, "play_context", lambda ctx, **kw: calls.update(context_uri=ctx, **kw))
    app.toggle_play()
    assert calls["context_uri"] == "spotify:playlist:p1"
    assert calls["offset_uri"] == TRACK.uri
    assert calls["position_ms"] == 61000
    assert not app._staged


def test_space_without_context_plays_in_album(app, monkeypatch) -> None:
    app._on_stage({"kind": "local", **local_session(9e9)}, None)
    calls = {}
    monkeypatch.setattr(app, "play_context", lambda ctx, **kw: calls.update(context_uri=ctx, **kw))
    app.toggle_play()
    assert calls["context_uri"] == TRACK.album_uri
    assert calls["offset_uri"] == TRACK.uri
    assert calls["position_ms"] == 61000


def test_space_resolves_album_for_old_sessions(app, monkeypatch) -> None:
    """Sessions saved before album uris were recorded look the album up."""
    old = local_session(9e9)
    del old["track"]["album_uri"]
    app._on_stage({"kind": "local", **old}, None)
    monkeypatch.setattr(app, "call_api",
                        lambda fn, then=None, refresh=True, describe="",
                        on_error=None: then(fn()))
    monkeypatch.setattr(app.api, "track", lambda track_id: TRACK)
    calls = {}
    monkeypatch.setattr(app, "play_context", lambda ctx, **kw: calls.update(context_uri=ctx, **kw))
    app.toggle_play()
    assert calls["context_uri"] == TRACK.album_uri
    assert calls["position_ms"] == 61000


def test_real_playback_replaces_staged(app) -> None:
    app._on_stage({"kind": "remote", "track": TRACK.to_dict(),
                   "progress_ms": 0, "context_uri": None, "up_next": []}, None)
    live = PlaybackState(is_playing=True, progress_ms=5, track=QUEUED)
    app._on_playback(live, None)
    assert not app._staged and app.playback is live


# -- session persistence ---------------------------------------------------------

def test_session_saved_only_for_our_device(app) -> None:
    ours = Device("dev1", "zpotify", "computer", True, 80)
    theirs = Device("phone", "Phone", "smartphone", True, 80)

    app.playback = PlaybackState(is_playing=True, progress_ms=1000, track=TRACK,
                                 device=theirs, context_uri=None)
    app._poll_at = time.monotonic()
    app._maybe_save_session()
    assert cfg.read_session() is None           # phone sessions are not ours

    app.playback = PlaybackState(is_playing=True, progress_ms=1000, track=TRACK,
                                 device=ours, context_uri="spotify:album:a1")
    app.up_next = [QUEUED]
    app._maybe_save_session()
    saved = cfg.read_session()
    assert saved is not None
    assert saved["track"]["id"] == "t1"
    assert saved["context_uri"] == "spotify:album:a1"
    assert saved["up_next"][0]["id"] == "t2"
    assert saved["saved_at"] > 0


# -- radio fill for an empty staged queue -----------------------------------------

RADIO = [Track(f"r{i}", f"spotify:track:r{i}", f"R{i}", ("A",), "Al", 1000)
         for i in range(12)]


def _stage_remote(app):
    app._on_stage({"kind": "remote", "track": TRACK.to_dict(),
                   "progress_ms": 0, "context_uri": None, "up_next": []}, None)


def test_empty_staged_queue_requests_radio(app, monkeypatch) -> None:
    submitted = []
    monkeypatch.setattr(app.workers, "submit",
                        lambda fn, cb=None: submitted.append((fn, cb)))
    _stage_remote(app)
    assert any(fn == app._fetch_radio for fn, _ in submitted)
    app._on_radio(RADIO[:10], None)
    assert len(app.up_next) == 10
    assert app.up_next_is_radio


def test_radio_failure_schedules_retry_then_gives_up(app) -> None:
    _stage_remote(app)
    for _ in range(2):
        app._on_radio(None, RuntimeError("503"))
        assert app._radio_retry_at is not None
        app._radio_retry_at = None
    app._on_radio(None, RuntimeError("503"))
    assert app._radio_retry_at is None  # third strike: stop retrying


def test_queue_poll_does_not_clobber_staged_radio(app) -> None:
    _stage_remote(app)
    app._on_radio(RADIO[:10], None)
    app._on_queue([], None)  # dead session's queue is empty — must not wipe
    assert len(app.up_next) == 10 and app.up_next_is_radio


def test_enter_on_staged_radio_row_plays_that_row(app, monkeypatch) -> None:
    _stage_remote(app)
    app._on_radio(RADIO[:10], None)
    calls = {}
    monkeypatch.setattr(app, "play_track", lambda track, **kw: calls.update(track=track, **kw))
    app.skip_to_queue_index(3)
    assert calls == {"track": RADIO[3]}  # the chosen row, in its own album
    assert not app._staged


def test_fetch_radio_excludes_current_and_dedupes(app, monkeypatch) -> None:
    _stage_remote(app)
    class R:
        tracks = [TRACK, RADIO[0], RADIO[0], *RADIO[1:12]]
    monkeypatch.setattr(app.api, "search", lambda q, limit=20: R())
    radio = app._fetch_radio()
    assert TRACK.id not in [t.id for t in radio]
    assert len(radio) == 10
    assert len({t.id for t in radio}) == 10


def test_play_track_sends_context_never_uris(app, monkeypatch) -> None:
    """librespot 0.8 rejects bare-uris plays (403 "Restriction violated"),
    so a track always plays as an offset into a context."""
    calls = {}
    monkeypatch.setattr(app.api, "play", lambda **kw: calls.update(kw))
    # run the queued call synchronously instead of on the control pool
    monkeypatch.setattr(app, "call_api",
                        lambda fn, then=None, refresh=True, describe="",
                        on_error=None: fn())
    app.play_track(TRACK)
    assert calls["context_uri"] == TRACK.album_uri
    assert calls["offset_uri"] == TRACK.uri
    assert calls.get("uris") is None

    calls.clear()
    app.play_track(TRACK, context_uri="spotify:collection:tracks")
    assert calls["context_uri"] == "spotify:collection:tracks"
    assert calls["offset_uri"] == TRACK.uri


def test_play_track_rejects_malformed_uris(app, monkeypatch) -> None:
    calls = {}
    monkeypatch.setattr(app.api, "play", lambda **kw: calls.update(kw))
    monkeypatch.setattr(app, "call_api",
                        lambda fn, then=None, refresh=True, describe="",
                        on_error=None: fn())
    notes = []
    monkeypatch.setattr(app, "notify", lambda m, error=False: notes.append(m))
    for uri in ("", "spotify:track:", "spotify:episode:x"):
        app.play_track(Track("x", uri, "X", ("A",), "Al", 1, album_uri="spotify:album:a"))
    assert not calls                     # nothing sent to Spotify
    assert all("nothing playable" in n for n in notes) and len(notes) == 3


# -- helpers ----------------------------------------------------------------------

def _mk_track(i: int) -> Track:
    return Track(f"t{i}", f"spotify:track:{'z'*18}{i:04d}", f"S{i}", ("A",), "Al", 200000)


def _quiet_tick(app, now: float) -> None:
    """Run _tick with the polling timers pushed out (no worker submits)."""
    app._next_poll = now + 999
    app._next_queue_poll = now + 999
    app._tick(now)


def test_manual_play_flushes_old_audio(app, monkeypatch) -> None:
    """Enter on any list is a plain play: the old track's audio is cut."""
    thens = []
    monkeypatch.setattr(app, "call_api",
                        lambda fn, then=None, refresh=True, describe="",
                        on_error=None: thens.append(then))
    monkeypatch.setattr(app.api, "play", lambda **kw: None)
    app.audio._write(__import__("numpy").full((100, 2), 5, dtype="int16"))
    app.play_track(Track("q", "spotify:track:" + "q" * 22, "Q", ("A",), "Al", 1,
                         album_uri="spotify:album:a"))
    thens[-1](None)                           # simulate API success
    assert app.audio._buffered == 0           # old audio gone


# -- crossfade-aware track display ------------------------------------------------

def _enable_crossfade(app, seconds: float = 2.0) -> None:
    app.config.fade_seconds = seconds
    app.audio.set_crossfade(seconds)


def test_track_change_display_waits_for_audible_boundary(app) -> None:
    a, b = _mk_track(1), _mk_track(2)
    _enable_crossfade(app)
    app._adopt_playback(PlaybackState(is_playing=True, progress_ms=1000, track=a),
                        time.monotonic())
    # librespot streamed ahead: boundary marked but not yet audible
    app.audio._boundaries.append(10_000)

    late = PlaybackState(is_playing=True, progress_ms=5, track=b)
    app._on_playback(late, None)
    assert app.playback.track.id == a.id      # still showing the outgoing track
    assert app._pending_playback is not None

    app.audio._boundaries.clear()             # boundary reached the speakers
    app.audio._boundary_count += 1
    _quiet_tick(app, time.monotonic())
    assert app.playback.track.id == b.id      # now adopted
    assert app._pending_playback is None


def test_pending_track_discarded_after_user_action(app) -> None:
    a, b = _mk_track(1), _mk_track(2)
    _enable_crossfade(app)
    app._adopt_playback(PlaybackState(is_playing=True, progress_ms=1000, track=a),
                        time.monotonic())
    app.audio._boundaries.append(10_000)
    app._on_playback(PlaybackState(is_playing=True, progress_ms=5, track=b), None)
    assert app._pending_playback is not None
    app._mark_action()                        # user skipped/sought meanwhile
    app.audio._boundaries.clear()
    app.audio._boundary_count += 1
    _quiet_tick(app, time.monotonic())
    assert app._pending_playback is None
    assert app.playback.track.id == a.id      # stale snapshot not adopted


def test_remote_track_change_without_boundary_flushes(app) -> None:
    """A skip from another device must cut the big standing buffer, not let
    the old track play on for seconds."""
    import numpy as np

    a, b = _mk_track(1), _mk_track(2)
    _enable_crossfade(app)
    app._adopt_playback(PlaybackState(is_playing=True, progress_ms=1000, track=a),
                        time.monotonic())
    app.audio._write(np.full((500, 2), 5, dtype="int16"))
    app._on_playback(PlaybackState(is_playing=True, progress_ms=5, track=b), None)
    assert app.playback.track.id == b.id      # adopted immediately
    assert app._pending_playback is None
    assert app.audio._buffered == 0           # stale audio cut


def test_remote_seek_flushes_but_natural_jump_does_not(app) -> None:
    import numpy as np

    a = _mk_track(1)
    _enable_crossfade(app)
    app._adopt_playback(PlaybackState(is_playing=True, progress_ms=10_000, track=a),
                        time.monotonic())
    app.audio._write(np.full((500, 2), 5, dtype="int16"))
    # same track, +60s: a seek from another device
    app._on_playback(PlaybackState(is_playing=True, progress_ms=70_000, track=a), None)
    assert app.audio._buffered == 0

    # but with a boundary in flight (repeat-one restart), no flush
    app._adopt_playback(PlaybackState(is_playing=True, progress_ms=10_000, track=a),
                        time.monotonic())
    app.audio._write(np.full((500, 2), 5, dtype="int16"))
    app.audio._boundaries.append(10_000)
    app._on_playback(PlaybackState(is_playing=True, progress_ms=70_000, track=a), None)
    assert app.audio._buffered == 500


def test_near_end_park_without_boundary_cuts_over(app) -> None:
    """Poll beat the end_of_track event: park briefly; if no boundary ever
    arrives it was a remote skip near the end — flush and adopt."""
    import numpy as np

    a, b = _mk_track(1), _mk_track(2)
    _enable_crossfade(app)
    # 5s from the end of a 200s track: inside the near-end window
    app._adopt_playback(PlaybackState(is_playing=True, progress_ms=195_000, track=a),
                        time.monotonic())
    app.audio._write(np.full((500, 2), 5, dtype="int16"))
    app._on_playback(PlaybackState(is_playing=True, progress_ms=5, track=b), None)
    assert app._pending_playback is not None  # parked despite no boundary
    assert app.playback.track.id == a.id
    _quiet_tick(app, time.monotonic() + 3.5)  # 3s grace expired, no boundary
    assert app.playback.track.id == b.id
    assert app.audio._buffered == 0


def test_parked_failsafe_adopts_after_timeout(app) -> None:
    a, b = _mk_track(1), _mk_track(2)
    _enable_crossfade(app)
    app._adopt_playback(PlaybackState(is_playing=True, progress_ms=1000, track=a),
                        time.monotonic())
    app.audio._boundaries.append(10_000)      # boundary that never plays
    app._on_playback(PlaybackState(is_playing=True, progress_ms=5, track=b), None)
    assert app._pending_playback is not None
    _quiet_tick(app, time.monotonic() + 12.0 + app.config.fade_seconds + 1.0)
    assert app.playback.track.id == b.id      # failsafe: UI never wedges
    assert app._pending_playback is None


def test_crossfade_off_keeps_plain_adoption(app) -> None:
    """fade_seconds == 0 must leave track-change handling exactly as before:
    no parking, no flushing."""
    import numpy as np

    a, b = _mk_track(1), _mk_track(2)
    app._adopt_playback(PlaybackState(is_playing=True, progress_ms=1000, track=a),
                        time.monotonic())
    app.audio._write(np.full((500, 2), 5, dtype="int16"))
    app._on_playback(PlaybackState(is_playing=True, progress_ms=5, track=b), None)
    assert app.playback.track.id == b.id      # adopted immediately
    assert app.audio._buffered == 500         # nothing flushed
