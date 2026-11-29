"""Entry point Streamlit. Jalankan: streamlit run app.py

Pemilik: App Developer
"""
import streamlit as st

from ui import room, studio

st.set_page_config(page_title="AI Game Generator", page_icon="🎲", layout="wide")

code = st.query_params.get("room")
if code:
    room.render(code)
else:
    st.title("🎲 AI Game Generator")
    st.caption("Capstone DSGA Celerates. Kerangka awal, isi tiap halaman dikerjain per peran.")
    studio.render()
