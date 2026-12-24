#!/usr/bin/env python3
"""Validate the private Spotify live-control HTTP and Web UI contract."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPP = (ROOT / "components/usp_spotify_auth/spotify_auth.cpp").read_text()
HDR = (ROOT / "components/usp_spotify_auth/spotify_auth.h").read_text()
WEB = (ROOT / "firmware/webui/usp-web-ui.src.js").read_text()
PUBLIC = (ROOT / "firmware/ukraine-status-panel-public-first-flash.yaml").read_text()


def main() -> None:
    """Require fixed routes, empty-body POSTs and no token/provider surface."""
    routes = ("play", "pause", "next", "previous")
    assert '"/usp/spotify/player/status"' in CPP
    for action in routes:
        assert f'"/usp/spotify/player/{action}"' in CPP
    assert '__uspSpotifyCommand("previous")' in WEB
    assert '__uspSpotifyCommand("next")' in WEB
    assert '__uspSpotifyCommand(player.playing?"pause":"play")' in WEB
    assert "request->contentLength() != 0" in CPP
    assert 'body_not_allowed' in CPP
    assert "query_not_allowed" in CPP
    assert "request_control(command)" in CPP
    assert "PLAYER_PLAY" in HDR and "PLAYER_PREVIOUS" in HDR
    assert 'new Set(["play","pause","next","previous"])' in WEB
    assert 'method:"POST"' in WEB and 'credentials:"same-origin"' in WEB
    player = WEB[WEB.index("async __uspLoadSpotifyPlayer"):WEB.index("maintenancePanel(t)")]
    for secret in ("access_token", "refresh_token", "client_secret", "Authorization"):
        assert secret not in player
    for provider in ("api.spotify.com", "accounts.spotify.com"):
        assert provider not in player
    for route in ("/usp/spotify/player/status", "/usp/spotify/player/play",
                  "/usp/spotify/player/pause", "/usp/spotify/player/next",
                  "/usp/spotify/player/previous"):
        assert route not in PUBLIC
    print("SPOTIFY_LIVE_WEB_CONTROLS_STATIC=PASS fixed4 empty_body same_origin no_tokens no_public")


if __name__ == "__main__":
    main()
