"""真实年报分析与披露字段问答。"""
import streamlit as st

from src.dashboard import show_real

st.set_page_config(page_title="Banking Agent · 银行年度经营分析", page_icon=":material/account_balance:", layout="wide")
show_real()
