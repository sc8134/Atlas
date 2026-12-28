"""Coverage for the opt-in BitTorrent seeding of downloaded AI models."""

from __future__ import annotations

from pathlib import Path

from atlas_ai.llm.aria2_download_manager import (
    _TORRENT_PIECE_LENGTH,
    Aria2cDownloadManager,
    DownloadState,
    _bencode,
    _magnet_link,
    _write_minimal_torrent,
)


def _model_file(tmp_path: Path) -> Path:
    model = tmp_path / "model.gguf"
    model.write_bytes(b"0123456789" * 10)
    return model


def _manager(
    tmp_path: Path,
    *,
    aria2c_exists: bool,
    enable_bt_seeding: bool,
    model_exists: bool = True,
) -> Aria2cDownloadManager:
    aria2c = tmp_path / ("aria2c.exe" if aria2c_exists else "missing-aria2c.exe")
    if aria2c_exists:
        aria2c.write_bytes(b"fake")
    model = _model_file(tmp_path) if model_exists else tmp_path / "model.gguf"
    return Aria2cDownloadManager(
        model_path=model,
        download_url="http://example.com/model.gguf",
        aria2c_path=aria2c,
        enable_bt_seeding=enable_bt_seeding,
    )


def test_bencode_writer_roundtrips_scalars() -> None:
    assert _bencode(7) == b"i7e"
    assert _bencode("ab") == b"2:ab"
    assert _bencode([1, b"x"]) == b"li1e1:xe"
    assert _bencode({b"b": 1, b"a": 2}) == b"d1:ai2e1:bi1ee"


def test_minimal_torrent_contains_piece_hashes_and_infohash(
    tmp_path: Path,
) -> None:
    import hashlib

    model = _model_file(tmp_path)
    torrent_path, info_hash = _write_minimal_torrent(model)

    payload = torrent_path.read_bytes()
    # Trackerless torrent: bencoded dict holding only the info dictionary.
    assert payload.startswith(b"d4:infod")
    assert b"6:length" in payload
    assert b"4:name" in payload
    assert model.name.encode() in payload
    assert b"12:piece length" in payload
    expected_pieces = hashlib.sha1(model.read_bytes()).digest()
    # ...6:pieces<20-byte SHA-1 digest> closes the info dict and the torrent.
    assert payload.endswith(expected_pieces + b"ee")
    assert torrent_path.with_name(torrent_path.name + ".infohash").read_text(
        encoding="ascii"
    ).strip() == info_hash
    assert len(info_hash) == 40
    assert _magnet_link(info_hash, model.name).startswith(
        "magnet:?xt=urn:btih:" + info_hash
    )


def test_seeding_disabled_returns_false_without_side_effects(
    tmp_path: Path,
) -> None:
    manager = _manager(
        tmp_path, aria2c_exists=True, enable_bt_seeding=False
    )
    assert manager.start_seeding() is False
    assert not (tmp_path / "model.gguf.torrent").exists()


def test_seeding_missing_aria2c_logs_and_continues(tmp_path: Path) -> None:
    manager = _manager(
        tmp_path, aria2c_exists=False, enable_bt_seeding=True
    )
    assert manager.start_seeding() is False
    assert manager.get_progress().state == DownloadState.READY


def test_seeding_reuses_existing_torrent_without_rebuilding(
    tmp_path: Path,
) -> None:
    from unittest.mock import patch

    # Build with seeding off so no background thread races this test, then
    # flip the opt-in flag before calling start_seeding() directly.
    manager = _manager(tmp_path, aria2c_exists=True, enable_bt_seeding=False)
    manager.set_seeding_enabled(True)
    torrent_path, info_hash = _write_minimal_torrent(_model_file(tmp_path))
    assert torrent_path.is_file()

    with patch(
        "atlas_ai.llm.aria2_download_manager.subprocess.Popen"
    ) as popen:
        popen.return_value.poll.return_value = None
        assert manager.start_seeding() is True

    cmd = popen.call_args.args[0]
    assert "--bt-seed-unverified=true" in cmd
    assert "--enable-dht=true" in cmd
    # Explicit seed lifetime: indefinite while the toggle is on, instead of
    # aria2c's default exit after one uploaded copy.
    assert "--seed-ratio=0.0" in cmd
    assert str(torrent_path) in cmd
    assert popen.call_args.kwargs["stdout"] is not None

    # The sidecar records the hashed size and magnet_link() exposes the swarm.
    size_sidecar = torrent_path.with_name(torrent_path.name + ".size")
    assert size_sidecar.read_text(encoding="ascii").strip() == str(
        (_model_file(tmp_path)).stat().st_size
    )
    magnet = manager.magnet_link()
    assert magnet is not None
    assert magnet.startswith("magnet:?xt=urn:btih:" + info_hash)


def test_stale_torrent_from_partial_download_is_rebuilt(
    tmp_path: Path,
) -> None:
    from unittest.mock import patch

    model = _model_file(tmp_path)
    manager = _manager(tmp_path, aria2c_exists=True, enable_bt_seeding=False)
    manager.set_seeding_enabled(True)
    # Simulate a torrent hashed from an interrupted, shorter partial file.
    partial = tmp_path / "model.gguf"
    partial.write_bytes(b"partial-bytes-only")
    _write_minimal_torrent(partial)
    torrent_path = partial.with_name(partial.name + ".torrent")
    stale_bytes = torrent_path.read_bytes()

    model.write_bytes(b"0123456789" * 40)  # resumed file is now longer

    with patch(
        "atlas_ai.llm.aria2_download_manager.subprocess.Popen"
    ) as popen:
        popen.return_value.poll.return_value = None
        assert manager.start_seeding() is True

    rebuilt = torrent_path.read_bytes()
    assert rebuilt != stale_bytes
    assert torrent_path.with_name(torrent_path.name + ".size").read_text(
        encoding="ascii"
    ).strip() == str(model.stat().st_size)
    # The spawned seeder points at the rebuilt torrent for the real file.
    assert str(torrent_path) in popen.call_args.args[0]


def test_seeding_skipped_while_aria2_control_file_exists(
    tmp_path: Path,
) -> None:
    from unittest.mock import patch

    manager = _manager(tmp_path, aria2c_exists=True, enable_bt_seeding=False)
    control = tmp_path / "model.gguf.aria2"
    control.write_bytes(b"aria2 control")
    manager.set_seeding_enabled(True)

    with patch(
        "atlas_ai.llm.aria2_download_manager.subprocess.Popen"
    ) as popen:
        assert manager.start_seeding() is False
    popen.assert_not_called()
    # Nothing is hashed or written while the model is still partial.
    assert not (tmp_path / "model.gguf.torrent").exists()


def test_stop_seeding_terminates_running_process(tmp_path: Path) -> None:
    from unittest.mock import patch

    manager = _manager(tmp_path, aria2c_exists=True, enable_bt_seeding=False)
    manager.set_seeding_enabled(True)

    with patch(
        "atlas_ai.llm.aria2_download_manager.subprocess.Popen"
    ) as popen:
        popen.return_value.poll.return_value = None
        assert manager.start_seeding() is True
        assert manager.is_seeding() is True
        manager.stop_seeding()

    popen.return_value.terminate.assert_called_once()
    assert manager.is_seeding() is False
    # The opt-out also disables later automatic seeding triggers.
    assert manager.start_seeding() is False


def test_magnet_link_is_none_before_a_torrent_exists(tmp_path: Path) -> None:
    # Built with seeding off so no background seeding thread writes a torrent.
    manager = _manager(tmp_path, aria2c_exists=True, enable_bt_seeding=False)
    assert manager.magnet_link() is None
    assert manager.stop_seeding() is None



def test_torrent_piece_length_is_power_of_two() -> None:
    assert _TORRENT_PIECE_LENGTH & (_TORRENT_PIECE_LENGTH - 1) == 0
