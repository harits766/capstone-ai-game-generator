"""OfflinePlanner: Game Master cadangan tanpa LLM (berbasis aturan).

Dipakai kalau tidak ada API key, atau Gemini dan OpenAI dua-duanya gagal/kuota
habis. Memakai tool yang sama dengan agent LLM (GameMasterSession), jadi hasilnya
tetap dari ranking ML, bank konten, dan soal isian dari kalimat materi.

Alur: baca angka & kata kunci dari pesan -> profil acara -> ranking ML -> pilih
game teratas yang bisa dimainkan (Kuis Kilat butuh materi; tanpa materi pilih game
berikutnya yang punya bank konten) -> buat soal/konten -> siapkan room.
Tidak boleh import streamlit.
"""
from __future__ import annotations

import re

from core.contracts import AgentReply
from agent.session import EVENT_TYPES, GameMasterSession

_EVENT_WORDS = {
    "kajian": ("kajian", "pengajian", "liqo", "halaqah", "majelis", "taklim"),
    "kelas": ("kelas", "kuliah", "sekolah", "pelajaran", "mapel", "murid", "mahasiswa"),
    "sosialisasi": ("sosialisasi", "penyuluhan", "seminar", "workshop", "pelatihan"),
    "arisan": ("arisan", "kumpul", "reuni", "keluarga", "santai", "nongkrong", "gathering"),
}
_CUSTOM_WORDS = ("game custom", "game baru", "bikin game", "buat game", "rancang game")


def parse_message(message: str) -> dict:
    low = message.lower()
    out: dict = {}
    m = re.search(r"(\d{1,3})\s*(?:orang|org|peserta|pemain|anak|santri|mahasiswa)", low)
    if m:
        out["players"] = int(m.group(1))
    m = re.search(r"(\d{1,3})\s*(?:menit|mnt|min)\b", low)
    if m:
        out["duration_minutes"] = int(m.group(1))
    elif re.search(r"(\d)\s*jam", low):
        out["duration_minutes"] = 60
    for et, words in _EVENT_WORDS.items():
        if any(w in low for w in words):
            out["event_type"] = et
            break
    if "online" in low or "zoom" in low or "daring" in low:
        out["mode"] = "online"
    m = re.search(r"(?:tentang|materi(?:nya)?|topik(?:nya)?|tema(?:nya)?)\s*[:\-]?\s*([^,.\n]{3,60})", low)
    if m:
        out["topic"] = m.group(1).strip()
    for gid, words in (("kuis_kilat", ("kuis", "quiz")), ("tabu_kilat", ("tabu",)),
                       ("satu_frekuensi", ("frekuensi",)), ("undercover", ("undercover",)),
                       ("gelombang_pikiran", ("gelombang", "wavelength"))):
        if any(w in low for w in words):
            out["game"] = gid
            break
    if any(w in low for w in _CUSTOM_WORDS):
        out["custom_idea"] = message
    return out


class OfflinePlanner:
    def plan(self, session: GameMasterSession, message: str, reason: str = "") -> AgentReply:
        parsed = parse_message(message)
        profile = session.atur_profil_acara(**{k: parsed[k] for k in
                                               ("players", "duration_minutes", "event_type", "mode", "topic")
                                               if k in parsed})
        lines = []
        if reason:
            lines.append(f"_Mode cadangan tanpa AI ({reason}). Rekomendasi tetap dari model ML._")

        if "custom_idea" in parsed and session.designer is not None:
            res = session.rancang_game_custom(parsed["custom_idea"])
            if res.get("lolos_aturan_kunci"):
                room = session.siapkan_room(res["game_id"])
                lines.append(f"Aku rancang game custom **{res['judul']}** (mekanik {res['mekanik']}).")
                lines += [f"- {r}" for r in res["aturan"]]
                lines.append(self._room_line(room))
                return session.reply("\n".join(lines), offline=True)

        rec = session.rekomendasi_game(5)
        ranking = rec.get("ranking", [])
        if not ranking:
            lines.append("Ranking game belum tersedia, jadi aku belum bisa memilih game.")
            return session.reply("\n".join(lines), offline=True)

        choice = parsed.get("game")
        # Materi sudah diunggah untuk acara bermateri: produk ini memang untuk soal dari materi,
        # jadi Kuis Kilat diutamakan selama masih masuk 3 besar ranking.
        if (choice is None and session.document_text
                and profile.get("event_type") in ("kajian", "kelas", "sosialisasi")
                and any(r["game_id"] == "kuis_kilat" for r in ranking[:3])):
            choice = "kuis_kilat"
        if choice is None:
            for row in ranking:
                if not row["bisa_dimainkan"]:
                    continue
                if row["game_id"] == "kuis_kilat" and not session.document_text:
                    continue  # kuis butuh materi
                choice = row["game_id"]
                break
        choice = choice or ranking[0]["game_id"]
        top = next((r for r in ranking if r["game_id"] == choice), ranking[0])

        et = profile.get("event_type", "kelas")
        lines.append(
            f"Untuk {et} {profile['players']} orang, {profile['duration_minutes']} menit, "
            f"pilihan teratas yang bisa langsung dimainkan: **{top['judul']}** (skor {top['skor']:.2f}, "
            f"minat minggu depan {top['perkiraan_minat_minggu_depan']}).")
        others = [f"{r['judul']} ({r['skor']:.2f})" for r in ranking[:3] if r["game_id"] != choice]
        if others:
            lines.append("Alternatif: " + ", ".join(others) + ".")
        if choice == "kuis_kilat" and not session.document_text:
            lines.append("Kuis Kilat butuh materi. Unggah dokumen dulu supaya soalnya dari materi acara.")
            return session.reply("\n".join(lines), offline=True)

        room = session.siapkan_room(choice)
        lines.append(self._room_line(room))
        if choice == "kuis_kilat":
            rep = getattr(session.questions, "last_report", {})
            if rep.get("cadangan"):
                lines.append(f"{rep['cadangan']} soal berbentuk isian dari kalimat materi (dibuat tanpa AI).")
        elif session.content is not None:
            rep = getattr(session.content, "last_report", {})
            if rep.get("bank"):
                lines.append(f"Konten diambil dari bank {top['judul']} ({rep['bank']} item).")
        if et not in EVENT_TYPES:
            lines.append("Tips: sebut jenis acara (kajian/kelas/sosialisasi/arisan) biar rekomendasinya lebih pas.")
        return session.reply("\n".join(lines), offline=True)

    @staticmethod
    def _room_line(room: dict) -> str:
        if room.get("siap"):
            return (f"Room siap dibuka: {room['ronde']} ronde × {room['detik_per_ronde']} detik, maks "
                    f"{room['maks_peserta']} peserta (±{room['perkiraan_menit']} menit). Tekan **Buka room sekarang**.")
        return f"Room belum bisa disiapkan: {room.get('error', 'alasan tidak diketahui')}."
