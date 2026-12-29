import os
import re
import imaplib
import email
from email.header import decode_header
import email.utils
import datetime
import logging
import nh3
from django.conf import settings
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

_EMAIL_ALLOWED_TAGS = {
    "a", "abbr", "b", "blockquote", "br", "code", "col", "colgroup",
    "dd", "del", "div", "dl", "dt", "em", "h1", "h2", "h3", "h4", "h5", "h6",
    "hr", "i", "img", "ins", "li", "ol", "p", "pre", "q", "s", "small",
    "span", "strong", "sub", "sup", "table", "tbody", "td", "tfoot",
    "th", "thead", "tr", "u", "ul",
}

_EMAIL_ALLOWED_ATTRIBUTES = {
    "a": {"href", "title"},
    # Remote image src is stripped by default to block tracking pixels.
    "img": {"alt", "title", "width", "height"},
    "td": {"colspan", "rowspan", "align", "valign"},
    "th": {"colspan", "rowspan", "align", "valign"},
    "table": {"align", "border", "cellpadding", "cellspacing", "width"},
    "col": {"span"},
    "colgroup": {"span"},
    "ol": {"start", "type"},
}


def sanitize_email_html(raw_html: str) -> str:
    """Sanitize untrusted email HTML: strip scripts, event handlers, javascript: URLs, and remote images."""
    if not raw_html:
        return ""
    return nh3.clean(
        raw_html,
        tags=_EMAIL_ALLOWED_TAGS,
        attributes=_EMAIL_ALLOWED_ATTRIBUTES,
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer nofollow",
        strip_comments=True,
        clean_content_tags={"script", "style", "iframe", "object", "embed", "noscript"},
    )


def _decode_mime_header(header_value: str) -> str:
    """Decodes RFC 2047 encoded MIME header strings (e.g. =?UTF-8?B?...?=)."""
    if not header_value:
        return ""
    try:
        decoded_fragments = decode_header(header_value)
        parts = []
        for fragment, encoding in decoded_fragments:
            if isinstance(fragment, bytes):
                enc = encoding or "utf-8"
                try:
                    parts.append(fragment.decode(enc, errors="replace"))
                except Exception:
                    parts.append(fragment.decode("utf-8", errors="replace"))
            else:
                parts.append(str(fragment))
        return "".join(parts).strip()
    except Exception as e:
        logger.debug("Failed decoding header '%s': %s", header_value, e)
        return str(header_value)


def _format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / (1024 * 1024):.1f} MB"


def _get_imap_credentials():
    base_dir = getattr(settings, "BASE_DIR", None)
    if base_dir:
        env_file = os.path.join(base_dir, ".env")
        if os.path.exists(env_file):
            load_dotenv(env_file, override=True)
    else:
        load_dotenv(override=True)

    host = os.getenv("EMAIL_HOST") or getattr(settings, "EMAIL_HOST", "mail.hijbullah.me")
    port = int(os.getenv("EMAIL_IMAP_PORT", "993"))
    user = os.getenv("EMAIL_HOST_USER") or getattr(settings, "EMAIL_HOST_USER", "info@hijbullah.me")
    password = os.getenv("EMAIL_HOST_PASSWORD") or getattr(settings, "EMAIL_HOST_PASSWORD", "")

    return host, port, user, password


def get_imap_client():
    host, port, user, password = _get_imap_credentials()
    if not password:
        raise ValueError("EMAIL_HOST_PASSWORD is not configured.")

    client = imaplib.IMAP4_SSL(host, port, timeout=12)
    client.login(user, password)
    return client


def _escape_imap_quoted(value: str) -> str:
    """Sanitize and quote a string for safe use in IMAP SEARCH arguments."""
    cleaned = " ".join((value or "").replace("\r", " ").replace("\n", " ").split())
    cleaned = cleaned.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{cleaned}"'


def fetch_inbox_messages(limit: int = 25, search_term: str = "") -> dict:
    """
    Fetches the latest `limit` email headers from INBOX using server-side IMAP UID SEARCH
    and a single batch UID FETCH round-trip.
    """
    client = None
    try:
        client = get_imap_client()
        client.select("INBOX", readonly=True)

        clean_search = " ".join((search_term or "").split())
        if clean_search:
            quoted = _escape_imap_quoted(clean_search)
            try:
                status, data = client.uid("search", None, "OR", "FROM", quoted, "SUBJECT", quoted)
            except Exception:
                status, data = client.uid("search", None, "ALL")
        else:
            status, data = client.uid("search", None, "ALL")

        if status != "OK" or not data or not data[0]:
            return {
                "success": True,
                "total": 0,
                "mailbox": os.getenv("EMAIL_HOST_USER", "info@hijbullah.me"),
                "messages": [],
                "error": None,
            }

        all_uids = data[0].split()
        total_messages = len(all_uids)
        target_uids = all_uids[-limit:] if total_messages > limit else list(all_uids)
        if not target_uids:
            return {
                "success": True,
                "total": total_messages,
                "mailbox": os.getenv("EMAIL_HOST_USER", "info@hijbullah.me"),
                "messages": [],
                "error": None,
            }

        uid_set = b",".join(target_uids)
        res, fetch_data = client.uid(
            "fetch",
            uid_set,
            "(UID FLAGS BODY.PEEK[HEADER.FIELDS (SUBJECT FROM TO DATE CONTENT-TYPE)])",
        )
        if res != "OK" or not fetch_data:
            return {
                "success": True,
                "total": total_messages,
                "mailbox": os.getenv("EMAIL_HOST_USER", "info@hijbullah.me"),
                "messages": [],
                "error": None,
            }

        parsed_by_uid = {}
        for part in fetch_data:
            if not isinstance(part, tuple) or len(part) < 2:
                continue
            meta_bytes, header_bytes = part[0], part[1]
            meta_str = meta_bytes.decode("utf-8", errors="ignore") if isinstance(meta_bytes, bytes) else str(meta_bytes)
            uid_match = re.search(r"\bUID\s+(\d+)", meta_str)
            if not uid_match:
                continue
            uid_str = uid_match.group(1)

            try:
                is_unread = "\\Seen" not in meta_str

                parsed_msg = email.message_from_bytes(header_bytes)
                raw_subject = parsed_msg.get("Subject", "(No Subject)")
                subject = _decode_mime_header(raw_subject) or "(No Subject)"

                raw_from = parsed_msg.get("From", "")
                decoded_from = _decode_mime_header(raw_from)
                from_name, from_email_addr = email.utils.parseaddr(decoded_from)
                if not from_name:
                    from_name = from_email_addr or decoded_from

                raw_date = parsed_msg.get("Date", "")
                parsed_date = email.utils.parsedate_to_datetime(raw_date) if raw_date else None
                if parsed_date:
                    date_display = parsed_date.strftime("%b %d, %Y %I:%M %p")
                    timestamp = int(parsed_date.timestamp())
                else:
                    date_display = raw_date
                    timestamp = 0

                content_type = parsed_msg.get_content_type()
                has_attachments = "multipart/mixed" in content_type or "multipart/related" in content_type

                parsed_by_uid[uid_str] = {
                    "uid": uid_str,
                    "subject": subject,
                    "from_name": from_name,
                    "from_email": from_email_addr,
                    "from_raw": decoded_from,
                    "date_display": date_display,
                    "timestamp": timestamp,
                    "is_unread": is_unread,
                    "has_attachments": has_attachments,
                }
            except Exception as e:
                logger.warning("Error parsing IMAP message UID %s: %s", uid_str, e)
                continue

        # Order newest first matching reversed target_uids
        messages_list = []
        for uid_bytes in reversed(target_uids):
            uid_str = uid_bytes.decode()
            if uid_str in parsed_by_uid:
                messages_list.append(parsed_by_uid[uid_str])

        return {
            "success": True,
            "total": total_messages,
            "mailbox": os.getenv("EMAIL_HOST_USER", "info@hijbullah.me"),
            "messages": messages_list,
            "error": None,
        }

    except Exception as e:
        logger.exception("Failed to fetch INBOX messages: %s", e)
        return {
            "success": False,
            "total": 0,
            "mailbox": os.getenv("EMAIL_HOST_USER", "info@hijbullah.me"),
            "messages": [],
            "error": str(e),
        }
    finally:
        if client:
            try:
                client.close()
            except Exception:
                pass
            try:
                client.logout()
            except Exception:
                pass


def fetch_inbox_message_detail(uid: str) -> dict:
    """
    Fetches full body and attachments of a specific email by UID.
    """
    client = None
    try:
        client = get_imap_client()
        client.select("INBOX", readonly=True)

        res, data = client.uid("fetch", uid.encode(), "(RFC822)")
        if res != "OK" or not data or not data[0]:
            return {"success": False, "error": f"Message UID {uid} not found."}

        raw_email = None
        for part in data:
            if isinstance(part, tuple):
                raw_email = part[1]
                break

        if not raw_email:
            return {"success": False, "error": f"Unable to parse message content for UID {uid}."}

        msg = email.message_from_bytes(raw_email)

        subject = _decode_mime_header(msg.get("Subject", "(No Subject)"))
        from_raw = _decode_mime_header(msg.get("From", ""))
        from_name, from_email_addr = email.utils.parseaddr(from_raw)
        to_raw = _decode_mime_header(msg.get("To", ""))
        raw_date = msg.get("Date", "")
        parsed_date = email.utils.parsedate_to_datetime(raw_date) if raw_date else None
        if parsed_date:
            date_display = parsed_date.strftime("%B %d, %Y %I:%M %p")
        else:
            date_display = raw_date

        text_body = ""
        html_body = ""
        attachments = []

        if msg.is_multipart():
            part_index = 0
            for part in msg.walk():
                content_type = part.get_content_type()
                content_disposition = str(part.get("Content-Disposition", ""))
                filename = part.get_filename()

                if filename:
                    filename = _decode_mime_header(filename)
                    payload = part.get_payload(decode=True) or b""
                    attachments.append({
                        "index": part_index,
                        "filename": filename,
                        "content_type": content_type,
                        "size_bytes": len(payload),
                        "size_display": _format_size(len(payload)),
                    })
                elif "attachment" in content_disposition.lower():
                    payload = part.get_payload(decode=True) or b""
                    attachments.append({
                        "index": part_index,
                        "filename": f"attachment_{part_index}",
                        "content_type": content_type,
                        "size_bytes": len(payload),
                        "size_display": _format_size(len(payload)),
                    })
                elif content_type == "text/plain" and not text_body:
                    charset = part.get_content_charset() or "utf-8"
                    payload = part.get_payload(decode=True)
                    if payload:
                        try:
                            text_body = payload.decode(charset, errors="replace")
                        except Exception:
                            text_body = payload.decode("utf-8", errors="replace")
                elif content_type == "text/html" and not html_body:
                    charset = part.get_content_charset() or "utf-8"
                    payload = part.get_payload(decode=True)
                    if payload:
                        try:
                            html_body = payload.decode(charset, errors="replace")
                        except Exception:
                            html_body = payload.decode("utf-8", errors="replace")
                part_index += 1
        else:
            content_type = msg.get_content_type()
            charset = msg.get_content_charset() or "utf-8"
            payload = msg.get_payload(decode=True)
            decoded = ""
            if payload:
                try:
                    decoded = payload.decode(charset, errors="replace")
                except Exception:
                    decoded = payload.decode("utf-8", errors="replace")

            if content_type == "text/html":
                html_body = decoded
            else:
                text_body = decoded

        return {
            "success": True,
            "message": {
                "uid": uid,
                "subject": subject,
                "from_name": from_name or from_email_addr or from_raw,
                "from_email": from_email_addr,
                "from_raw": from_raw,
                "to_raw": to_raw,
                "date_display": date_display,
                "text_body": text_body,
                "html_body": sanitize_email_html(html_body),
                "attachments": attachments,
            }
        }
    except Exception as e:
        logger.exception("Failed to fetch message detail for UID %s: %s", uid, e)
        return {"success": False, "error": str(e)}
    finally:
        if client:
            try:
                client.close()
            except Exception:
                pass
            try:
                client.logout()
            except Exception:
                pass


def fetch_attachment_content(uid: str, attachment_index: int):
    """
    Extracts raw payload of an attachment by part index for downloading.
    Returns: (filename, payload_bytes, content_type) or (None, None, None)
    """
    client = None
    try:
        client = get_imap_client()
        client.select("INBOX", readonly=True)

        res, data = client.uid("fetch", uid.encode(), "(RFC822)")
        if res != "OK" or not data or not data[0]:
            return None, None, None

        raw_email = None
        for part in data:
            if isinstance(part, tuple):
                raw_email = part[1]
                break

        if not raw_email:
            return None, None, None

        msg = email.message_from_bytes(raw_email)
        current_index = 0
        for part in msg.walk():
            filename = part.get_filename()
            content_disposition = str(part.get("Content-Disposition", ""))
            if current_index == attachment_index and (filename or "attachment" in content_disposition.lower()):
                dec_filename = _decode_mime_header(filename) if filename else f"attachment_{attachment_index}"
                payload = part.get_payload(decode=True)
                content_type = part.get_content_type() or "application/octet-stream"
                return dec_filename, payload, content_type
            current_index += 1

        return None, None, None
    except Exception as e:
        logger.exception("Failed to fetch attachment index %s for UID %s: %s", attachment_index, uid, e)
        return None, None, None
    finally:
        if client:
            try:
                client.close()
            except Exception:
                pass
            try:
                client.logout()
            except Exception:
                pass


def delete_inbox_message(uid: str) -> dict:
    r"""
    Deletes a single email by UID from the server INBOX without expunging unrelated messages.
    Uses UID EXPUNGE <uid> when the server supports UIDPLUS; otherwise moves the message to Trash.
    """
    client = None
    try:
        client = get_imap_client()
        client.select("INBOX", readonly=False)

        uid_bytes = str(uid).encode()
        capabilities = {
            (cap.decode("utf-8", errors="ignore") if isinstance(cap, bytes) else str(cap)).upper()
            for cap in (getattr(client, "capabilities", None) or ())
        }

        if "UIDPLUS" in capabilities:
            res, _ = client.uid("store", uid_bytes, "+FLAGS", r"(\Deleted)")
            if res != "OK":
                return {"success": False, "error": f"Failed to mark message UID {uid} for deletion on server."}
            exp_res, _ = client.uid("expunge", uid_bytes)
            if exp_res != "OK":
                return {"success": False, "error": f"Failed to expunge message UID {uid} on server."}
            return {"success": True, "uid": str(uid), "method": "uid_expunge"}

        # Server lacks UIDPLUS: move to Trash instead of running global EXPUNGE
        trash_candidates = ("INBOX.Trash", "Trash")
        if "MOVE" in capabilities:
            for folder in trash_candidates:
                mv_res, _ = client.uid("move", uid_bytes, folder)
                if mv_res == "OK":
                    return {"success": True, "uid": str(uid), "method": "move_trash", "folder": folder}

        for folder in trash_candidates:
            cp_res, _ = client.uid("copy", uid_bytes, folder)
            if cp_res == "OK":
                client.uid("store", uid_bytes, "+FLAGS", r"(\Deleted)")
                return {"success": True, "uid": str(uid), "method": "copy_trash", "folder": folder}

        return {"success": False, "error": "Server does not support UIDPLUS and Trash mailbox could not be accessed."}
    except Exception as e:
        logger.exception("Failed to delete IMAP message UID %s: %s", uid, e)
        return {"success": False, "error": str(e)}
    finally:
        if client:
            try:
                client.close()
            except Exception:
                pass
            try:
                client.logout()
            except Exception:
                pass

