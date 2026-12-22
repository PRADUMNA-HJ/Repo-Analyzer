"""Safe GitHub source URL builder preventing arbitrary redirect or XSS schemes."""
import re
from typing import Optional
from urllib.parse import quote

_OWNER_REPO_RE = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$")
_REF_RE = re.compile(r"^[A-Za-z0-9_.\-/]{1,100}$")


def build_safe_github_source_url(
    repo_url: Optional[str],
    ref: Optional[str],
    file_path: Optional[str],
    start_line: Optional[int] = None,
    end_line: Optional[int] = None,
) -> Optional[str]:
    """Construct a safe https://github.com/owner/repo/blob/ref/path#L... link.

    Returns None if inputs are missing, malformed, or not strictly on github.com.
    """
    if not repo_url or not file_path:
        return None
    cleaned = repo_url.strip().rstrip("/")
    if not cleaned.startswith("https://github.com/"):
        return None
    if "fictional-demo-org" in cleaned.lower():
        return None

    slug = cleaned[len("https://github.com/"):]
    if slug.endswith(".git"):
        slug = slug[:-4]
    if not _OWNER_REPO_RE.match(slug):
        return None

    safe_ref = (ref or "main").strip()
    if not _REF_RE.match(safe_ref) or ".." in safe_ref:
        safe_ref = "main"

    norm_path = file_path.replace("\\", "/").lstrip("/")
    if ".." in norm_path.split("/"):
        return None

    encoded_path = "/".join(quote(seg, safe="") for seg in norm_path.split("/") if seg)
    encoded_ref = "/".join(quote(seg, safe="") for seg in safe_ref.split("/") if seg)
    url = f"https://github.com/{slug}/blob/{encoded_ref}/{encoded_path}"

    if start_line and start_line > 0:
        if end_line and end_line > start_line:
            url += f"#L{int(start_line)}-L{int(end_line)}"
        else:
            url += f"#L{int(start_line)}"
    return url
