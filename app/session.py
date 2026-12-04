"""Who is signed in, for this browser session.

The server keeps sessions (auth.py stores only a hash of the token). The browser keeps the token in a cookie so that
a page refresh or a new tab stays signed in: a session cookie normally, or a 14-day cookie with "Remember me".
Streamlit cannot set HttpOnly cookies, so the cookie is written by a tiny script; it is SameSite=Strict and is
useless once the server-side session ends (logout, expiry, password change).
"""
import streamlit as st
import streamlit.components.v1 as components

import auth
import db

COOKIE = 'rc_session'
ss = st.session_state


def raw():
    """This browser session's own database connection (system scope: use company_db() for HR data)."""
    if '_raw' not in ss:
        ss['_raw'] = db.connect()
    return ss['_raw']


def current_user():
    """The signed-in user, re-checked on every page load (logout elsewhere, expiry or deactivation end it)."""
    token = ss.get('token') or st.context.cookies.get(COOKIE)
    u = auth.session_user(raw(), token) if token else None
    if u:
        ss['token'], ss['user'] = token, u
    else:
        ss.pop('token', None)
        ss.pop('user', None)
    return u


def company_db():
    u = ss['user']
    return db.Scoped(raw(), u['company_id'], u['full_name'])


def refresh_user():
    ss['user'] = auth.user(raw(), ss['user']['id'])


def sign_in(user, remember):
    token = auth.create_session(raw(), user['id'], remember)
    ss.update(token=token, user=user,
              _cookie=('set', token, auth.REMEMBER_DAYS * 86400 if remember else None))


def sign_out():
    auth.end_session(raw(), ss.get('token'))
    ss.clear()
    ss['_cookie'] = ('clear',)


def flush_cookie():
    """Write or clear the browser cookie after a sign-in or sign-out (runs on the next page that renders)."""
    op = ss.pop('_cookie', None)
    if not op:
        return
    if op[0] == 'set':
        age = f'; max-age={op[2]}' if op[2] else ''
        value = f'{COOKIE}={op[1]}; path=/; SameSite=Strict{age}'
    else:
        value = f'{COOKIE}=; path=/; max-age=0; SameSite=Strict'
    components.html(f"<script>window.parent.document.cookie = '{value}';</script>", height=0)
