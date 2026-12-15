"""Sesi penuh tanpa UI: timer (epoch absolut), tick otomatis, sampai final."""
from core import config
from engine.room import Phase
from tests.conftest import make_spec


def test_sesi_penuh_3_ronde_sampai_final(store, clock):
    room = store.create_room(make_spec("quiz", rounds=3, seconds=10), now=clock())
    ids = [store.join(room.code, f"P{i}", now=clock())[1] for i in range(3)]
    store.start(room.code, room.host_token, now=clock())
    assert store.view(room.code, now=clock()).phase is Phase.BRIEF

    # Timing: semua transisi hanya butuh waktu berjalan, tanpa aksi host.
    clock.advance(config.BRIEF_SECONDS + 1)
    store.tick_all(now=clock())
    assert store.view(room.code, now=clock()).phase is Phase.QUESTION

    for round_no in range(1, 4):
        clock.advance(config.QUESTION_READ_SECONDS + 1)
        store.tick_all(now=clock())
        view = store.view(room.code, now=clock())
        assert view.phase is Phase.ANSWER
        assert view.deadline is not None and view.deadline > clock()
        q = view.question
        for i, pid in enumerate(ids):
            store.submit(room.code, pid, q.answer_index if i == 0 else (q.answer_index + 1) % 4,
                         now=clock())
        view = store.view(room.code, now=clock())
        assert view.phase is Phase.REVEAL
        clock.advance(config.REVEAL_SECONDS + 1)
        store.tick_all(now=clock())
        assert store.view(room.code, now=clock()).phase is Phase.SCORE
        clock.advance(config.SCORE_SECONDS + 1)
        store.tick_all(now=clock())

    view = store.view(room.code, now=clock())
    assert view.phase is Phase.FINAL
    assert view.round_no == 3
    assert len(view.players) == 3
    assert view.players[0].score == 3 * config.POINTS_CORRECT
    assert [p.score for p in view.players] == [300, 0, 0]


def test_deadline_epoch_absolut(store, clock):
    room = store.create_room(make_spec("quiz", rounds=3, seconds=20), now=clock())
    store.join(room.code, "A", now=clock())
    store.join(room.code, "B", now=clock())
    store.start(room.code, room.host_token, now=clock())
    clock.advance(config.BRIEF_SECONDS + 1)
    store.tick_all(now=clock())
    clock.advance(config.QUESTION_READ_SECONDS + 1)
    store.tick_all(now=clock())
    view = store.view(room.code, now=clock())
    start_deadline = view.deadline
    clock.advance(5)
    view2 = store.view(room.code, now=clock())
    assert view2.deadline == start_deadline  # tidak bergeser saat dibaca
    assert view2.seconds_left == view.seconds_left - 5


def test_batas_60_menit_memaksa_final(store, clock):
    room = store.create_room(make_spec("kubu", rounds=15, seconds=120), now=clock())
    store.join(room.code, "A", now=clock())
    store.join(room.code, "B", now=clock())
    store.start(room.code, room.host_token, now=clock())
    clock.advance(config.MAX_SESSION_SECONDS + 1)
    store.tick_all(now=clock())
    assert store.view(room.code, now=clock()).phase is Phase.FINAL


def test_join_tidak_bisa_setelah_mulai(store, clock):
    room = store.create_room(make_spec(), now=clock())
    store.join(room.code, "A", now=clock())
    store.join(room.code, "B", now=clock())
    store.start(room.code, room.host_token, now=clock())
    try:
        store.join(room.code, "C", now=clock())
    except Exception as exc:
        assert "sudah berjalan" in str(exc)
    else:
        raise AssertionError("join setelah mulai harus ditolak")
