"""Tests for librespot player-event parsing (the --onevent hook lines)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from zpotify.player.librespot import Librespot, _parse_player_event, stale_librespot_pids


def test_end_of_track_line_parses() -> None:
    event = _parse_player_event("end_of_track 6bIkBV2Wpw08A8KDJA7psE 228821")
    assert event is not None
    assert event.kind == "end_of_track"
    assert event.data["track_id"] == "6bIkBV2Wpw08A8KDJA7psE"
    assert event.data["position_ms"] == 228821


def test_transport_events_map_to_existing_kinds() -> None:
    assert _parse_player_event("playing tid 0").kind == "playing"
    assert _parse_player_event("paused tid 1000").kind == "paused"
    assert _parse_player_event("stopped tid").kind == "stopped"


def test_uninteresting_and_malformed_lines_ignored() -> None:
    assert _parse_player_event("preloading tid") is None
    assert _parse_player_event("session_connected") is None
    assert _parse_player_event("") is None
    assert _parse_player_event("   ") is None
    # missing fields degrade, never crash
    bare = _parse_player_event("end_of_track")
    assert bare is not None and "track_id" not in bare.data
    weird = _parse_player_event("playing tid not-a-number")
    assert weird is not None and "position_ms" not in weird.data


# -- orphan isolation -------------------------------------------------------------------

CACHE = Path("/Users/me/.config/zpotify/librespot")
LR = f"/opt/homebrew/bin/librespot --name zpotify --backend pipe --cache {CACHE} --onevent x"


def test_orphaned_librespot_is_stale_but_ours_is_not() -> None:
    ps = "\n".join([
        f"  100     1 {LR}",                                      # orphan (init)
        "  200    50 /usr/bin/python /Users/me/.local/bin/zpotify",
        f"  201   200 {LR}",                                      # live app's player
        "  300    50 python /tmp/scratch/play.py",
        f"  301   300 {LR}",                                      # parent isn't zpotify
        f"  400   999 {LR}",                                      # parent gone
        "  500     1 /opt/homebrew/bin/librespot --name other --cache /elsewhere",
        f"  600     1 /bin/grep {LR}",                            # not librespot itself
        "garbage line",
    ])
    assert sorted(stale_librespot_pids(ps, CACHE)) == [100, 301, 400]


def test_cache_dir_match_is_exact() -> None:
    ps = f"  100     1 /opt/homebrew/bin/librespot --cache {CACHE}-old --name zpotify"
    assert stale_librespot_pids(ps, CACHE) == []
    ps = f"  100     1 /opt/homebrew/bin/librespot --name zpotify --cache {CACHE}"
    assert stale_librespot_pids(ps, CACHE) == [100]  # cache as the last arg


def test_event_hook_ignores_librespots_we_did_not_launch(tmp_path) -> None:
    lr = Librespot(cache_dir=tmp_path)
    lr._write_event_hook()
    env = {"PATH": os.environ.get("PATH", ""), "PLAYER_EVENT": "end_of_track",
           "TRACK_ID": "tid", "POSITION_MS": "5"}
    subprocess.run([str(lr._hook_path)], env=env, check=True)
    assert lr._events_path.read_text() == ""   # an orphan's events are dropped
    env["ZPOTIFY_EVENTS_LOG"] = str(lr._events_path)
    subprocess.run([str(lr._hook_path)], env=env, check=True)
    assert lr._events_path.read_text() == "end_of_track tid 5\n"
