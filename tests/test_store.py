import pytest

from core.contracts import ValidationError
from engine.room import Phase
from tests.conftest import make_spec


def test_kode_room_dan_join(store, clock):
    room = store.create_room(make_spec(), now=clock())
    assert len(room.code) == 5
    assert all(c in "ABCDEFGHJKLMNPQRSTUVWXYZ23456789" for c in room.code)
    view, pid = store.join(room.code, "Ana", now=clock())
    assert len(view.players) == 1
    assert view.players[0].id == pid
    with pytest.raises(ValidationError):
        store.join(room.code, "ana", now=clock())  # nama dobel
    with pytest.raises(ValidationError):
        store.join(room.code, "  ", now=clock())


def test_maksimal_20_room_aktif(store, clock):
    for i in range(20):
        store.create_room(make_spec(), now=clock())
    assert store.stats()["active"] == 20
    with pytest.raises(ValidationError) as exc:
        store.create_room(make_spec(), now=clock())
    assert "20 room aktif" in str(exc.value)


def test_room_idle_lebih_2_jam_dihapus(store, clock):
    room = store.create_room(make_spec(), now=clock())
    code = room.code
    clock.advance(2 * 60 * 60 + 1)
    store.tick_all(now=clock())
    assert store.get(code) is None


def test_room_selesai_tidak_menghitung_kuota(store, clock):
    from engine.store import FINISHED_RETENTION_SECONDS

    room = store.create_room(make_spec(), now=clock())
    store.join(room.code, "A", now=clock())
    store.join(room.code, "B", now=clock())
    store.start(room.code, room.host_token, now=clock())
    store.end(room.code, room.host_token, now=clock())
    assert store.stats()["active"] == 0
    clock.advance(FINISHED_RETENTION_SECONDS + 1)
    store.tick_all(now=clock())
    assert store.get(room.code) is None


def test_host_token_wajib(store, clock):
    room = store.create_room(make_spec(), now=clock())
    store.join(room.code, "A", now=clock())
    store.join(room.code, "B", now=clock())
    with pytest.raises(ValidationError):
        store.start(room.code, "token-palsu", now=clock())
    store.start(room.code, room.host_token, now=clock())
    assert store.view(room.code, now=clock()).phase is Phase.BRIEF


def test_start_butuh_2_pemain(store, clock):
    room = store.create_room(make_spec(), now=clock())
    store.join(room.code, "A", now=clock())
    with pytest.raises(ValidationError):
        store.start(room.code, room.host_token, now=clock())


def test_version_compare_and_set(store, clock):
    room = store.create_room(make_spec(), now=clock())
    store.join(room.code, "A", now=clock())
    store.join(room.code, "B", now=clock())
    store.start(room.code, room.host_token, now=clock())
    version = store.view(room.code, now=clock()).version
    with pytest.raises(ValidationError):
        store.advance(room.code, room.host_token, version=version - 1, now=clock())
    store.advance(room.code, room.host_token, version=version, now=clock())


def test_join_ditolak_saat_game_berjalan(store, clock):
    room = store.create_room(make_spec(), now=clock())
    store.join(room.code, "A", now=clock())
    store.join(room.code, "B", now=clock())
    store.start(room.code, room.host_token, now=clock())
    with pytest.raises(ValidationError):
        store.join(room.code, "C", now=clock())
