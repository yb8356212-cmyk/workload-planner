"""Login session ka logic (Streamlit se alag, taake test ho sake).

'state' st.session_state hota hai (ya test mein ek dict). Token sirf server ki session
memory mein rehta hai. Page refresh karne par session khatam, dobara login karna parta hai.
Token 60 minute mein expire hota hai; expire hone par agle click par user logout ho jata hai.
"""
from src.services import auth_service as auth
from src.utils.exceptions import AuthenticationError

TOKEN_KEY = "auth_token"
FLASH_KEY = "flash_message"


def get_token(state):
    return state.get(TOKEN_KEY)


def login(state, username, password, db_path=None):
    """Login karta hai aur token session mein rakhta hai. Galat credentials par AuthenticationError."""
    token = auth.login_user(username, password, db_path)
    state[TOKEN_KEY] = token
    return token


def logout(state, message=None):
    """Token aur session ka sara data mita deta hai (FR-11). Sirf page chhupana logout nahi hota."""
    state.pop(TOKEN_KEY, None)
    for key in list(state.keys()):
        try:
            del state[key]
        except Exception:
            pass  # kuch widget keys hataye nahi ja sakte, token phir bhi hat chuka hai
    if message:
        state[FLASH_KEY] = message


def current_user(state, db_path=None):
    """Logged-in user ya None. Expired/invalid token par session saaf kar ke None."""
    token = state.get(TOKEN_KEY)
    if not token:
        return None
    try:
        return auth.get_current_user(token, db_path)
    except AuthenticationError as exc:
        logout(state, str(exc))
        return None