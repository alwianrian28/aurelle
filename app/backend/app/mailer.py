"""Outgoing email through Resend (https://resend.com): account links and the newsletter welcome.

Without RESEND_API_KEY nothing is sent and `send` answers False, so callers keep their
no-provider behaviour. A failed send never breaks the request that asked for it: it is logged
and answered False.
"""
import html

import requests

from .config import mail_from, mail_reply_to, resend_api_key, shop_origin

RESEND_URL = "https://api.resend.com/emails"
TIMEOUT_S = 8  # sent inside the request (serverless hosts stop background work), so it stays short


def enabled() -> bool:
    return resend_api_key() is not None


def _post(payload: dict, key: str) -> requests.Response:
    return requests.post(RESEND_URL, json=payload, headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT_S)


def send(to: str, subject: str, paragraphs: list[str], button: tuple[str, str] | None = None) -> bool:
    """Send one plain, branded email. `button` is (label, url). True when Resend accepted it."""
    key = resend_api_key()
    if not key:
        return False
    text = "\n\n".join(paragraphs) + (f"\n\n{button[0]}: {button[1]}" if button else "")
    # Every value is escaped: paragraphs may carry what a customer typed (a name, an address).
    body = "".join(f'<p style="margin:0 0 16px">{html.escape(p)}</p>' for p in paragraphs)
    if button:
        body += (f'<p style="margin:24px 0"><a href="{html.escape(button[1], quote=True)}" style="display:inline-block;padding:14px 28px;border-radius:999px;'
                 f'background:#151922;color:#ffffff;text-decoration:none;font-size:13px;letter-spacing:.12em;text-transform:uppercase">{html.escape(button[0])}</a></p>'
                 f'<p style="margin:0 0 16px;font-size:12px;color:#777d85;word-break:break-all">{html.escape(button[1])}</p>')
    page = (f'<div style="max-width:520px;margin:0 auto;padding:32px 24px;font-family:Helvetica,Arial,sans-serif;font-size:15px;line-height:1.6;color:#151922">'
            f'<p style="margin:0 0 28px;font-family:Georgia,serif;font-size:22px;letter-spacing:.3em">AURELLE</p>{body}</div>')
    payload: dict = {"from": mail_from(), "to": [to], "subject": subject, "text": text, "html": page}
    if mail_reply_to():
        payload["reply_to"] = mail_reply_to()
    try:
        res = _post(payload, key)
    except requests.RequestException as exc:
        print(f"[mail] could not reach Resend: {type(exc).__name__}", flush=True)
        return False
    if res.status_code >= 300:
        # Resend's message says what is wrong (unverified domain, test-mode recipient); no secrets in it.
        print(f"[mail] Resend refused ({res.status_code}): {res.text[:300]}", flush=True)
        return False
    return True


# Wording per language; anything else falls back to English.
_ACCOUNT = {
    "en": {
        "verify": ("Confirm your email", ["Welcome to Aurelle.", "Please confirm this email address to finish setting up your account. The link works once and expires in 24 hours."], "Confirm email"),
        "reset": ("Reset your password", ["We received a request to reset the password of your Aurelle account.", "The link works once and expires in 15 minutes. If you did not ask for this, you can ignore this email: your password stays the same."], "Set a new password"),
    },
    "id": {
        "verify": ("Konfirmasi email Anda", ["Selamat datang di Aurelle.", "Mohon konfirmasi alamat email ini untuk menyelesaikan pembuatan akun Anda. Tautan hanya bisa dipakai sekali dan berlaku 24 jam."], "Konfirmasi email"),
        "reset": ("Atur ulang password Anda", ["Kami menerima permintaan untuk mengatur ulang password akun Aurelle Anda.", "Tautan hanya bisa dipakai sekali dan berlaku 15 menit. Jika Anda tidak memintanya, abaikan email ini: password Anda tidak berubah."], "Buat password baru"),
    },
}
_WELCOME = {
    "en": ("You are on the Aurelle list", ["Thank you for subscribing.", "You will hear from us about new collections and exclusive invitations.", "If you did not sign up, or want to stop receiving these emails, reply to this message and we will remove your address."], "Visit the shop"),
    "id": ("Anda terdaftar di newsletter Aurelle", ["Terima kasih sudah berlangganan.", "Kami akan mengabari Anda tentang koleksi baru dan undangan eksklusif.", "Jika Anda tidak mendaftar, atau ingin berhenti menerima email ini, balas pesan ini dan kami akan menghapus alamat Anda."], "Kunjungi toko"),
}


def send_account_link(kind: str, to: str, token: str, locale: str) -> bool:
    """`kind` is "verify" or "reset"; the link opens the matching page of the shop."""
    subject, paragraphs, label = _ACCOUNT.get(locale, _ACCOUNT["en"])[kind]
    page = "verify-email" if kind == "verify" else "reset-password"
    return send(to, subject, paragraphs, (label, f"{shop_origin()}/auth/{page}?token={token}"))


def send_newsletter_welcome(to: str, locale: str) -> bool:
    subject, paragraphs, label = _WELCOME.get(locale, _WELCOME["en"])
    return send(to, subject, paragraphs, (label, f"{shop_origin()}/store"))
