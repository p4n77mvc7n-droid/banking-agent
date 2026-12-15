"""真实年报分析与披露字段问答。"""
import streamlit as st

from src.dashboard import show_real

st.set_page_config(page_title="银行年报分析 · 收入与息差", page_icon="🏦", layout="wide")
show_real()
