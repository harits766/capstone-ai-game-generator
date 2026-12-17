"""Bagian GenAI Engineer: agent Game Master.

- session.py     : GameMasterSession, 7 tool sebagai fungsi Python biasa (dipakai
                   agent LLM maupun planner cadangan).
- game_master.py : GameMaster (core.adapters.GameMasterAgent), agent LangChain
                   create_agent + middleware batas panggilan & fallback model.
- planner.py     : OfflinePlanner, cadangan tanpa LLM berbasis aturan.
Tidak boleh import streamlit.
"""
