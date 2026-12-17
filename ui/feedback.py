"""Form feedback di akhir game (HP peserta & layar host) + halaman admin Feedback & Alert."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.feedback import MAX_COMMENT_CHARS, Feedback
from engine.store import RoomView
from ui import state, theme

_SCALE = {1: "1 😕", 2: "2", 3: "3 😐", 4: "4", 5: "5 🤩"}


def form(view: RoomView, role: str, who: str) -> None:
    """Satu feedback per orang per room. role: host / peserta."""
    done_key = f"fb-done-{view.code}-{who}"
    done = st.session_state.get(done_key)
    if done:
        st.success("Makasih feedback-nya! 🙏 Ini bantu sistem milih game yang lebih pas.")
        if done == "antre":
            st.warning("Feedback belum terkirim ke server, sistem coba kirim ulang otomatis.")
        elif done == "lokal" and role == "host":
            st.warning("Penyimpanan permanen belum aktif (secret GITHUB_TOKEN kosong): feedback "
                       "hilang saat app reboot dan tidak terlihat di app admin.")
        return
    with st.form(f"fb-{view.code}-{who}", border=True):
        st.markdown("#### 💬 Gimana gamenya?")
        tepat = st.select_slider("Gamenya pas buat acara ini?", options=list(_SCALE), value=4,
                                 format_func=_SCALE.get, key=f"fb-tepat-{view.code}-{who}")
        seru = st.select_slider("Seru nggak?", options=list(_SCALE), value=4, format_func=_SCALE.get,
                                key=f"fb-seru-{view.code}-{who}")
        lagi = st.radio("Mau main game ini lagi?", ["Mau", "Nggak"], horizontal=True,
                        key=f"fb-lagi-{view.code}-{who}")
        komentar = st.text_area("Komentar (opsional)", max_chars=MAX_COMMENT_CHARS, height=80,
                                key=f"fb-kom-{view.code}-{who}",
                                placeholder="Mis. aturannya agak bingung, waktunya kurang, seru banget!")
        sent = st.form_submit_button("Kirim feedback", type="primary", width="stretch")
    if sent:
        try:
            fb = Feedback(room_code=view.code, game_id=view.game_id, game_title=view.game_title,
                          mechanic=view.mechanic, role=role, tepat=tepat, seru=seru,
                          main_lagi=lagi == "Mau", komentar=komentar, players=len(view.players),
                          rec_rank=state.recommendation_rank(view.game_id), is_custom=view.is_custom)
            where = state.get_feedback_store().add(fb)
        except Exception:
            st.error("Feedback gagal disimpan. Coba lagi sebentar.")
            return
        st.session_state[done_key] = where
        st.rerun()


# ------------------------------------------------------------------ admin
_ICON = {"merah": "🔴", "kuning": "🟡", "info": "🔵"}


def _alerts(alerts) -> None:
    if not alerts:
        st.success("✅ Semua metrik di atas ambang. Tidak ada tindakan yang perlu dilakukan.")
        return
    for a in alerts:
        box = st.error if a.level == "merah" else st.warning if a.level == "kuning" else st.info
        box(f"{_ICON.get(a.level, '')} **{a.judul}**\n\n{a.detail}\n\n**Saran:** {a.saran}")


def _retrain_block(services, df) -> None:
    """Model feedback hasil retrain + tombol latih ulang sekarang."""
    st.markdown("#### 🧠 Retrain model dari feedback")
    ranker = services.ranker if services.has("ranker") else None
    fm = getattr(ranker, "feedback_model", None) or {}
    if fm:
        c = st.columns(4)
        c[0].metric("Status model feedback", "Aktif" if fm.get("status") == "aktif" else "Belum aktif",
                    help=fm.get("status"))
        c[1].metric("Feedback dipakai latih", fm.get("n_total", 0))
        c[2].metric("Prior kepuasan", "-" if fm.get("prior") is None else fm["prior"])
        rho = fm.get("spearman_model_vs_kepuasan")
        c[3].metric("Spearman model vs pengguna", "-" if rho is None else rho,
                    help="Seberapa sejalan urutan skor ML dengan kepuasan pengguna (-1..1)")
        st.caption(f"Dilatih {fm.get('trained_at', '-')}: {fm.get('status')}. Game butuh minimal "
                   f"{fm.get('min_per_game')} feedback; model aktif mulai {fm.get('min_total')} feedback.")
    else:
        st.caption("Model feedback belum pernah dilatih.")
    if st.button("🧠 Retrain sekarang pakai feedback terbaru", key="fb-retrain", width="stretch"):
        from core import feedback as core_feedback
        from models import train

        try:
            core_feedback.LOCAL_PATH.parent.mkdir(parents=True, exist_ok=True)
            if len(df):
                df.to_csv(core_feedback.LOCAL_PATH, index=False)
            with st.spinner("Melatih ulang model tren, daya tarik, dan feedback (±30 detik)..."):
                report = train.main()
        except Exception as exc:  # jangan sampai admin crash
            st.error(f"Retrain gagal: {type(exc).__name__}")
            return
        state.get_services.clear()
        st.session_state["fb-retrain-done"] = report.get("feedback_model", {})
        st.rerun()
    done = st.session_state.pop("fb-retrain-done", None)
    if done is not None:
        st.success(f"Retrain selesai · model feedback: {done.get('status')} · {done.get('n_total', 0)} feedback.")
    st.caption("Retrain dari tombol ini berlaku di app admin sampai di-reboot. Retrain permanen jalan otomatis "
               "tiap Senin (GitHub Actions): data baru + feedback dari branch `data`, lalu hasilnya di-merge ke "
               "main dan dipakai app host.")


def render(services) -> None:
    from models import monitoring

    theme.hero("🚨 Feedback & Alert", "Feedback host & peserta, akurasi rekomendasi, kesehatan model, "
                                      "data/model drift, dan saran tindakan.")
    store = state.get_feedback_store()
    if st.button("🔄 Muat ulang feedback", key="fb-reload"):
        store.refresh(0)
    df = store.frame(max_age=30)  # feedback ditulis app host: tarik ulang dari GitHub tiap 30 dtk
    if not store.token:
        st.error("Secret **GITHUB_TOKEN** belum diisi di app admin ini, jadi feedback dari app host "
                 "tidak bisa dibaca. Isi token yang sama dengan app host lalu Reboot app.")
    elif store.status.get("last_error"):
        st.warning(f"Gagal baca feedback dari GitHub: {store.status['last_error']}")
    result = monitoring.evaluate(df)
    m = result["metrics"]

    cols = st.columns(4)
    cols[0].metric("Feedback masuk", m.get("feedback_n", 0))
    acc = m.get("akurasi_rekomendasi")
    cols[1].metric("Akurasi rekomendasi", "-" if acc is None else f"{acc:.0%}",
                   help="Persen feedback yang menilai game tepat (>= 4/5)")
    top3 = m.get("akurasi_top3")
    cols[2].metric("Akurasi game Top-3 ML", "-" if top3 is None else f"{top3:.0%}")
    cols[3].metric("Precision@3 model", m.get("precision_at_3") if m.get("precision_at_3") is not None else "-")

    st.markdown("#### Alert & rekomendasi")
    _alerts(result["alerts"])

    _retrain_block(services, df)

    games = m.get("feedback_per_game") or {}
    st.markdown("#### Feedback per game (ikut menggeser ranking ML)")
    if games:
        table = pd.DataFrame([{"game": s["judul"], "feedback": s["n"], "tepat (1-5)": s["tepat"],
                               "seru (1-5)": s["seru"], "mau main lagi": f"{s['main_lagi']:.0%}",
                               "akurasi": f"{s['akurasi']:.0%}", "kepuasan (0-1)": s["kepuasan"],
                               "bobot ke ranking": f"{s['bobot']:.0%}"} for s in games.values()])
        st.dataframe(table, hide_index=True, width="stretch")
        st.caption("Skor ranking = (1 - bobot) x skor model + bobot x kepuasan. Bobot naik sesuai jumlah "
                   "feedback, maks 20%.")
    else:
        st.caption("Belum ada feedback. Form muncul di HP peserta & layar host saat game selesai.")

    comments = df[df["komentar"].astype(str).str.strip() != ""] if len(df) else df
    if len(comments):
        st.markdown("#### Komentar terbaru")
        st.dataframe(comments.sort_values("timestamp", ascending=False)[
            ["timestamp", "game_title", "role", "tepat", "seru", "komentar"]].head(50),
            hide_index=True, width="stretch")

    with st.expander("Kesehatan data & model"):
        drift = m.get("data_drift") or {}
        st.markdown(f"- Minggu data terakhir: **{m.get('last_week', '-')}** ({m.get('data_age_days', '-')} hari lalu)")
        for col, info in drift.items():
            st.markdown(f"- Data drift {col}: maks **{info['max']}** std ({info['game']})")
        md = m.get("model_drift")
        if md:
            st.markdown(f"- Model drift: MAE {md['weeks']} minggu terakhir {md['recent_mae']} vs test "
                        f"{md['test_mae']} (rasio **{md['ratio']}**)")
        st.markdown(f"- Model tren lebih baik dari naif: **{m.get('gain_vs_naive')}** · ROC-AUC daya tarik "
                    f"**{m.get('roc_auc_appeal')}**")
    with st.expander("Ambang batas"):
        st.dataframe(pd.DataFrame([{"metrik": v["label"], "min": v.get("min", ""), "maks": v.get("max", ""),
                                    "waspada": v.get("warn", "")} for v in result["thresholds"].values()]),
                     hide_index=True, width="stretch")
    st.caption(f"Penyimpanan feedback: {store.backend}"
               + (f" · sync terakhir {store.status['last_sync']}" if store.status.get("last_sync") else "")
               + (f" · error: {store.status['last_error']}" if store.status.get("last_error") else ""))
    if len(df):
        st.download_button("⬇️ Unduh feedback.csv", df.to_csv(index=False).encode("utf-8"), "feedback.csv")
