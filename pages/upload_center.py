"""Dedicated Upload Documents page for bulk PDF/image AI extraction & saving."""

from __future__ import annotations

import streamlit as st

from src.utils.ui_helpers import require_auth
from src.utils.upload_hub import render_document_upload_hub

user_id, business_id, ctx = require_auth()

done = render_document_upload_hub(user_id, business_id, ctx, is_onboarding=False)
if done:
    st.switch_page("pages/overview.py")
