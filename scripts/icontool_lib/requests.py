"""Icon request intake, coverage-gap ranking and package inventory imports."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .appfilter import (
    _COMPONENT_INFO_RE,
    _af_component_index,
    _af_item,
    _norm_component,
    _parse_component,
)
from .common import (
    APPFILTER_RES,
    DRAWABLE_VEC,
    ERA_PREFIXES,
    GLYPH_PREFIX,
    PLACEHOLDER_PREFIX,
    TP_PREFIX,
    _display_path,
    _github_json,
    _is_dynamic_variant,
    _preview_png_paths,
    _read,
    _repo_relative_path,
    _write,
)

COVERAGE_GAP_PUBLIC_SOURCES: tuple[dict[str, str], ...] = (
    {
        "name": "Arcticons",
        "url": "https://raw.githubusercontent.com/Arcticons-Team/Arcticons/HEAD/newicons/appfilter.xml",
    },
    {
        "name": "Delta Icons",
        "url": "https://raw.githubusercontent.com/Delta-Icons/android/HEAD/app/src/main/res/xml/appfilter.xml",
    },
    {
        "name": "Lawnicons",
        "url": "https://raw.githubusercontent.com/LawnchairLauncher/lawnicons/HEAD/app/assets/appfilter.xml",
    },
)


def _issue_field(body: str, label: str) -> str:
    lines = (body or "").splitlines()
    start: int | None = None
    label_lower = label.lower()
    for index, line in enumerate(lines):
        if line.strip().lower() == f"### {label_lower}":
            start = index + 1
            break
    if start is None:
        return ""

    values: list[str] = []
    for line in lines[start:]:
        if line.startswith("### "):
            break
        values.append(line)
    value = re.sub(r"\n{3,}", "\n\n", "\n".join(values)).strip()
    if value.lower() in {"_no response_", "no response", "none", "n/a"}:
        return ""
    return value


def _package_from_play_url(value: str) -> str:
    match = re.search(r"[?&]id=([A-Za-z0-9._]+)", value or "")
    return match.group(1) if match else ""


def _issue_labels(issue: dict[str, object]) -> set[str]:
    labels = issue.get("labels") or []
    names: set[str] = set()
    if isinstance(labels, list):
        for label in labels:
            if isinstance(label, dict):
                name = str(label.get("name") or "")
            else:
                name = str(label)
            if name:
                names.add(name)
    return names


# Android needs two or more dot-separated segments, each starting with a letter.
ANDROID_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")


def _is_icon_request(issue: dict[str, object]) -> bool:
    """True for the icon request form, labeled or not.

    GitHub drops a form's `icon-request` label when the repo has no label by
    that name, so the form's title prefix and field headings count too.
    """
    if "icon-request" in _issue_labels(issue):
        return True
    if str(issue.get("title") or "").strip().lower().startswith("[icon]"):
        return True
    headings = {line.strip().lower() for line in str(issue.get("body") or "").splitlines()}
    return (
        {"### app name", "### package name"} <= headings
        or {"### app name", "### phone brand and model"} <= headings
    )


# Answers to the request form's "Where did the app come from?" dropdown.
REQUEST_SOURCE_LABEL = "Where did the app come from?"
REQUEST_SYSTEM_APP_PREFIX = "it came with my phone"
REQUEST_PLAY_PREFIX = "google play"


def _request_source(value: str) -> str:
    lowered = value.strip().lower()
    if lowered.startswith(REQUEST_SYSTEM_APP_PREFIX):
        return "system"
    if lowered.startswith(REQUEST_PLAY_PREFIX):
        return "play"
    return "other" if lowered else ""


def _normalize_issue(issue: dict[str, object]) -> dict[str, object]:
    body = str(issue.get("body") or "")
    package_name = _issue_field(body, "Package name")
    if not package_name:
        package_name = _package_from_play_url(
            _issue_field(body, "Play Store link") or _issue_field(body, "Play Store URL")
        )

    # The current form has one optional field for either value; older issues
    # used a separate "ComponentInfo (optional)" field.
    advanced = _issue_field(body, "Package name or ComponentInfo (optional)")
    component_raw = _issue_field(body, "ComponentInfo (optional)") or advanced
    component = ""
    if component_raw:
        try:
            component = _norm_component(component_raw)
        except ValueError:
            component = ""
    if not package_name and component:
        package_name = _parse_component(component)[0]
    if not package_name and advanced and ANDROID_PACKAGE_RE.match(advanced.strip()):
        package_name = advanced.strip()

    return {
        "number": int(issue.get("number") or 0),
        "title": str(issue.get("title") or ""),
        "url": str(issue.get("html_url") or ""),
        "app_name": _issue_field(body, "App name"),
        "package": package_name.strip(),
        "component": component,
        "source": _request_source(_issue_field(body, REQUEST_SOURCE_LABEL)),
        "device": _issue_field(body, "Phone brand and model"),
        "labels": _issue_labels(issue),
    }


def _load_issues_from_file(path: Path) -> list[dict[str, object]]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(raw, dict) and isinstance(raw.get("issues"), list):
        raw = raw["issues"]
    if not isinstance(raw, list):
        raise ValueError("issue input must be a JSON list or an object with an issues list")
    return [item for item in raw if isinstance(item, dict)]


def _fetch_icon_request_issues(repo: str, errors: list[str]) -> list[dict[str, object]]:
    issues: list[dict[str, object]] = []
    page = 1
    while True:
        endpoint = f"issues?state=open&per_page=100&page={page}"
        data = _github_json(repo, endpoint, errors)
        if not isinstance(data, list):
            break
        page_issues = [
            item for item in data
            if isinstance(item, dict) and "pull_request" not in item and _is_icon_request(item)
        ]
        issues.extend(page_issues)
        if len(data) < 100:
            break
        page += 1
    return issues


def _coverage_drawable_base(drawable: str) -> str:
    name = drawable.strip().removesuffix(".xml").removesuffix(".png").removesuffix(".webp")
    if name.startswith(GLYPH_PREFIX):
        name = name.removeprefix(GLYPH_PREFIX)
    for prefix in ERA_PREFIXES:
        if name.startswith(prefix):
            return name.removeprefix(prefix)
    if name.startswith(PLACEHOLDER_PREFIX):
        return name.removeprefix(PLACEHOLDER_PREFIX)
    return name


def _coverage_humanize(value: str) -> str:
    cleaned = re.sub(r"[_\-.]+", " ", _coverage_drawable_base(value)).strip()
    return " ".join(part.capitalize() for part in cleaned.split())


def _coverage_drawable_priority(drawable: str) -> tuple[int, str]:
    if drawable.startswith("ios18_"):
        return (0, drawable)
    if drawable.startswith(TP_PREFIX):
        return (1, drawable)
    if drawable.startswith("ios26_lg_"):
        return (2, drawable)
    if drawable.startswith("ios17_"):
        return (3, drawable)
    if drawable.startswith("ios16_"):
        return (4, drawable)
    if drawable.startswith("ios15_"):
        return (5, drawable)
    if drawable.startswith("ios14_"):
        return (6, drawable)
    if drawable.startswith(PLACEHOLDER_PREFIX):
        return (7, drawable)
    return (8, drawable)


def _coverage_existing_drawables_by_base() -> dict[str, str]:
    drawables: set[str] = set()
    for path in _preview_png_paths():
        drawables.add(path.stem)
    for path in DRAWABLE_VEC.glob("*.xml"):
        drawables.add(path.stem)

    by_base: dict[str, str] = {}
    for drawable in sorted(drawables):
        if (
            drawable.startswith(GLYPH_PREFIX)
            or drawable.endswith(("_mono", "_themed"))
            or _is_dynamic_variant(drawable)
        ):
            continue
        base = _coverage_drawable_base(drawable)
        if not base:
            continue
        current = by_base.get(base)
        if current is None or _coverage_drawable_priority(drawable) < _coverage_drawable_priority(current):
            by_base[base] = drawable
    return by_base


def _coverage_slug(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    return re.sub(r"_+", "_", value)


def _coverage_candidate_keys(candidate: dict[str, object]) -> list[str]:
    keys: list[str] = []
    for drawable in sorted(candidate["drawables"]):  # type: ignore[index]
        keys.append(_coverage_drawable_base(str(drawable)))
    for title in sorted(candidate["titles"]):  # type: ignore[index]
        keys.append(_coverage_slug(str(title)))
    package_name = str(candidate["package"])
    package_parts = [part for part in package_name.split(".") if part]
    keys.extend(_coverage_slug(part) for part in reversed(package_parts[-3:]))
    return [key for key in dict.fromkeys(keys) if key]


def _coverage_parse_source_spec(spec: str) -> tuple[str, str]:
    if "=" in spec:
        name, locator = spec.split("=", 1)
        return name.strip() or locator.strip(), locator.strip()
    path = _repo_relative_path(spec)
    return path.stem or spec, spec


def _coverage_read_source(locator: str, timeout: float) -> str:
    if re.match(r"https?://", locator, re.IGNORECASE):
        request = urllib.request.Request(
            locator,
            headers={
                "Accept": "application/xml,text/xml,*/*",
                "User-Agent": "iOSIconPack-coverage-gap",
            },
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8-sig")
    return _repo_relative_path(locator).read_text(encoding="utf-8-sig")


def _coverage_parse_appfilter_source(name: str, locator: str, content: str) -> list[dict[str, object]]:
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise ValueError(f"{name}: XML parse error: {exc}") from exc

    signals: list[dict[str, object]] = []
    for element in root.iter():
        component = (element.get("component") or "").strip()
        if not component:
            continue
        try:
            normalized = _norm_component(component)
            package_name, _ = _parse_component(normalized)
        except ValueError:
            continue

        drawable = (
            element.get("drawable")
            or element.get("name")
            or element.get("prefix")
            or ""
        ).strip()
        title = (element.get("name") or _coverage_humanize(drawable)).strip()
        if not title:
            title = package_name.split(".")[-1]
        signals.append(
            {
                "source": name,
                "kind": "public",
                "package": package_name,
                "component": normalized,
                "drawable": _coverage_drawable_base(drawable),
                "title": title,
            }
        )
    return signals


def _coverage_issue_signals(raw_issues: list[dict[str, object]], include_all: bool) -> list[dict[str, object]]:
    signals: list[dict[str, object]] = []
    for issue in raw_issues:
        if not include_all and not _is_icon_request(issue):
            continue
        normalized = _normalize_issue(issue)
        package_name = str(normalized.get("package") or "")
        component = str(normalized.get("component") or "")
        if component:
            try:
                package_name, _ = _parse_component(component)
            except ValueError:
                pass
        if not package_name:
            continue
        app_name = str(normalized.get("app_name") or normalized.get("title") or package_name)
        signals.append(
            {
                "source": "request",
                "kind": "request",
                "package": package_name,
                "component": component,
                "drawable": "",
                "title": app_name,
                "number": int(normalized.get("number") or 0),
                "url": str(normalized.get("url") or ""),
            }
        )
    return signals


def _inventory_package_from_line(line: str) -> str:
    stripped = line.strip()
    lower = stripped.lower()
    if lower.startswith("package:"):
        value = stripped.split(":", 1)[1].strip()
        if "=" in value:
            value = value.rsplit("=", 1)[1].strip()
        return value

    package_match = re.search(r"Package\s+\[([A-Za-z0-9._]+)\]", stripped)
    if package_match:
        return package_match.group(1)

    key_match = re.search(r"\b(?:packageName|package)\s*[:=]\s*['\"]?([A-Za-z0-9._]+)", stripped)
    if key_match:
        return key_match.group(1)

    return _package_from_play_url(stripped)


def _inventory_label_from_line(line: str) -> str:
    stripped = line.strip()
    for pattern in (
        r"application-label(?:-[a-zA-Z0-9_]+)?\s*:\s*['\"]?(.+?)['\"]?$",
        r"(?:app\s*name|app_name|appLabel|label|title)\s*[:=]\s*['\"]?(.+?)['\"]?$",
    ):
        match = re.search(pattern, stripped, re.IGNORECASE)
        if match:
            return match.group(1).strip().strip("'\"")
    return ""


def _inventory_users_from_line(line: str) -> tuple[set[str], bool]:
    users: set[str] = set()
    work_profile = bool(re.search(r"\bwork[- ]?profile\b", line, re.IGNORECASE))
    for match in re.finditer(r"\buser(?:Id)?\s*[:= ]\s*(\d+)", line, re.IGNORECASE):
        users.add(match.group(1))
    for match in re.finditer(r"\bprofile\s*[:= ]\s*(\d+)", line, re.IGNORECASE):
        users.add(match.group(1))
    if any(user != "0" for user in users):
        work_profile = True
    return users, work_profile


def _inventory_new_record(package_name: str) -> dict[str, object]:
    return {
        "package": package_name,
        "labels": set(),
        "components": set(),
        "users": set(),
        "work_profile": False,
    }


def _inventory_record_key(package_name: str) -> str:
    return package_name.strip().lower()


def _inventory_add_record(
    records: dict[str, dict[str, object]],
    package_name: str,
) -> dict[str, object]:
    key = _inventory_record_key(package_name)
    record = records.setdefault(key, _inventory_new_record(package_name.strip()))
    return record


def _inventory_add_component(record: dict[str, object], component: str) -> None:
    try:
        normalized = _norm_component(component)
    except ValueError:
        return
    components = record["components"]
    if isinstance(components, set):
        components.add(normalized)


def _inventory_add_label(record: dict[str, object], label: str) -> None:
    label = label.strip()
    if not label:
        return
    labels = record["labels"]
    if isinstance(labels, set):
        labels.add(label)


def _inventory_add_users(record: dict[str, object], users: set[str], work_profile: bool) -> None:
    current = record["users"]
    if isinstance(current, set):
        current.update(users)
    if work_profile:
        record["work_profile"] = True


def _inventory_json_items(raw: object) -> list[dict[str, object]]:
    if isinstance(raw, dict):
        for key in ("packages", "apps", "inventory", "items", "requests"):
            value = raw.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        return [raw]
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    return []


def _inventory_records_from_json(raw: object) -> list[dict[str, object]]:
    records: dict[str, dict[str, object]] = {}
    for item in _inventory_json_items(raw):
        package_name = str(
            item.get("package")
            or item.get("packageName")
            or item.get("package_name")
            or item.get("id")
            or ""
        ).strip()
        component = str(
            item.get("component")
            or item.get("componentInfo")
            or item.get("component_info")
            or item.get("activity")
            or ""
        ).strip()
        if component and not package_name:
            try:
                package_name, _ = _parse_component(_norm_component(component))
            except ValueError:
                package_name = ""
        if not package_name:
            package_name = _package_from_play_url(str(item.get("playStoreUrl") or item.get("play_store_url") or ""))
        if not package_name:
            continue

        record = _inventory_add_record(records, package_name)
        if component:
            _inventory_add_component(record, component)
        for label_key in ("label", "appLabel", "app_name", "appName", "name", "title"):
            _inventory_add_label(record, str(item.get(label_key) or ""))
        users: set[str] = set()
        for user_key in ("user", "userId", "user_id", "profile", "profileId", "profile_id"):
            value = item.get(user_key)
            if isinstance(value, list):
                users.update(str(part) for part in value if str(part).strip())
            elif value is not None and str(value).strip():
                users.add(str(value).strip())
        work_profile = bool(item.get("workProfile") or item.get("work_profile"))
        if any(user != "0" for user in users):
            work_profile = True
        _inventory_add_users(record, users, work_profile)

    return _inventory_finalize_records(records)


def _inventory_records_from_text(text: str) -> list[dict[str, object]]:
    records: dict[str, dict[str, object]] = {}
    current: dict[str, object] | None = None

    for line in text.splitlines():
        package_name = _inventory_package_from_line(line)
        if package_name:
            current = _inventory_add_record(records, package_name)

        for component_match in _COMPONENT_INFO_RE.finditer(line):
            component = f"ComponentInfo{{{component_match.group(1)}/{component_match.group(2)}}}"
            try:
                component_package, _ = _parse_component(_norm_component(component))
            except ValueError:
                continue
            component_record = _inventory_add_record(records, component_package)
            _inventory_add_component(component_record, component)
            current = component_record

        if current is not None:
            label = _inventory_label_from_line(line)
            if label:
                _inventory_add_label(current, label)
            users, work_profile = _inventory_users_from_line(line)
            _inventory_add_users(current, users, work_profile)

    return _inventory_finalize_records(records)


def _inventory_finalize_records(records: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    finalized: list[dict[str, object]] = []
    for record in records.values():
        labels = sorted(str(label) for label in record.get("labels", set()) if str(label).strip())
        components = sorted(str(component) for component in record.get("components", set()) if str(component).strip())
        users = sorted(str(user) for user in record.get("users", set()) if str(user).strip())
        work_profile = bool(record.get("work_profile")) or any(user != "0" for user in users)
        finalized.append(
            {
                "package": str(record.get("package") or ""),
                "labels": labels,
                "app_name": labels[0] if labels else str(record.get("package") or ""),
                "components": components,
                "users": users,
                "work_profile_ambiguous": work_profile or len(users) > 1,
            }
        )
    return sorted(finalized, key=lambda item: str(item["package"]))


def _inventory_load(path: Path) -> tuple[list[dict[str, object]], str]:
    text = path.read_text(encoding="utf-8-sig")
    stripped = text.lstrip()
    if stripped.startswith(("{", "[")):
        try:
            raw = json.loads(text)
        except json.JSONDecodeError:
            raw = None
        if raw is not None:
            return _inventory_records_from_json(raw), "json"
    return _inventory_records_from_text(text), "text"


def _inventory_issue_url(package_name: str) -> str:
    return f"https://play.google.com/store/apps/details?id={package_name}"


def _inventory_classify_records(
    records: list[dict[str, object]],
    by_component: dict[str, str],
    by_package: dict[str, list[tuple[str, str]]],
) -> list[dict[str, object]]:
    classified: list[dict[str, object]] = []
    for record in records:
        package_name = str(record.get("package") or "")
        components = [str(component) for component in record.get("components", [])]
        covered_by = _coverage_local_evidence(package_name, set(components), by_component, by_package)
        component = components[0] if components else ""
        status = "covered" if covered_by else ("ready-to-map" if component else "needs-component")
        suggested_appfilter = (
            f'<item component="{component}" drawable="TODO_DRAWABLE" />'
            if component and not covered_by
            else ""
        )
        classified.append(
            {
                "app_name": str(record.get("app_name") or package_name),
                "package": package_name,
                "component_info": component,
                "components": components,
                "play_store_url": _inventory_issue_url(package_name),
                "status": status,
                "covered_by": covered_by,
                "work_profile_ambiguous": bool(record.get("work_profile_ambiguous")),
                "users": list(record.get("users", [])),
                "candidate_appfilter_item": suggested_appfilter,
                # Keys match the icon request form's field labels.
                "request_record": {
                    "App name": str(record.get("app_name") or package_name),
                    "Play Store link": _inventory_issue_url(package_name),
                    "Package name or ComponentInfo (optional)": component or package_name,
                    "Anything else": (
                        "Imported from local package inventory; verify personal/work-profile component before mapping."
                        if record.get("work_profile_ambiguous")
                        else "Imported from local package inventory."
                    ),
                },
            }
        )
    return classified


# Blueprint 2.5.1 and 2.6.0 email in-app requests as IconRequest-<yyyyMMdd_HHmmss>.zip
# holding appfilter_<stamp>.xml, appmap_<stamp>.xml, theme_resources_<stamp>.xml
# and one <drawable>.png per app (dev.jahir.blueprint.data.requests.SendIconRequest).
# Each appfilter entry is "<!-- App name -->" followed by a multi-line <item>.
# App names are written unescaped, so the files are read with a regex, not XML.
REQUEST_ZIP_ITEM_RE = re.compile(
    r"(?:<!--(?P<name>(?:(?!-->).)*)-->\s*)?"
    r"<item\s+component=\"(?P<component>[^\"]*)\"\s+drawable=\"(?P<drawable>[^\"]*)\"\s*/>",
    re.S,
)
REQUEST_ZIP_MAX_MEMBER_BYTES = 4 * 1024 * 1024


def _request_zip_entries(text: str) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for match in REQUEST_ZIP_ITEM_RE.finditer(text):
        try:
            component = _norm_component(match.group("component"))
        except ValueError:
            continue
        entries.append(
            {
                "app_name": (match.group("name") or "").strip(),
                "component_info": component,
                "suggested_drawable": match.group("drawable").strip(),
            }
        )
    return entries


def _request_zip_read_archive(path: Path) -> list[tuple[str, str, set[str]]]:
    """Return (appfilter member, text, icon names) for each appfilter in a ZIP.

    Members are read in memory and size-checked first; nothing is extracted.
    """
    found: list[tuple[str, str, set[str]]] = []
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        icons = {
            Path(info.filename).stem
            for info in infos
            if info.filename.lower().endswith(".png") and not info.is_dir()
        }
        for info in infos:
            name = Path(info.filename).name
            if not (name.lower().startswith("appfilter") and name.lower().endswith(".xml")):
                continue
            if info.file_size > REQUEST_ZIP_MAX_MEMBER_BYTES:
                raise ValueError(f"{path.name}:{info.filename} is larger than {REQUEST_ZIP_MAX_MEMBER_BYTES} bytes")
            text = archive.read(info).decode("utf-8-sig", errors="replace")
            found.append((f"{path.name}:{info.filename}", text, icons))
    if not found:
        raise ValueError(f"{path.name} has no appfilter XML; is it an icon request ZIP?")
    return found


def _request_zip_sources(path: Path) -> list[tuple[str, str, set[str]]]:
    """Read a request ZIP, an extracted request folder, or a folder of ZIPs."""
    if path.is_file():
        return _request_zip_read_archive(path)
    if not path.is_dir():
        raise OSError(f"{path} does not exist")
    found: list[tuple[str, str, set[str]]] = []
    for archive in sorted(path.glob("*.zip")):
        found.extend(_request_zip_read_archive(archive))
    icons = {icon.stem for icon in path.glob("*.png")}
    for xml_path in sorted(path.glob("appfilter*.xml")):
        if xml_path.stat().st_size > REQUEST_ZIP_MAX_MEMBER_BYTES:
            raise ValueError(f"{xml_path.name} is larger than {REQUEST_ZIP_MAX_MEMBER_BYTES} bytes")
        found.append((xml_path.name, xml_path.read_text(encoding="utf-8-sig", errors="replace"), icons))
    if not found:
        raise ValueError(f"{path} has no request ZIPs or appfilter XML")
    return found


def _request_zip_records(
    sources: list[tuple[str, str, set[str]]],
    by_component: dict[str, str],
    by_package: dict[str, list[tuple[str, str]]],
    existing_by_base: dict[str, str],
) -> list[dict[str, object]]:
    merged: dict[str, dict[str, object]] = {}
    for source, text, icons in sources:
        for entry in _request_zip_entries(text):
            component = entry["component_info"]
            record = merged.get(component)
            if record is None:
                package_name, _ = _parse_component(component)
                record = {
                    "app_name": entry["app_name"] or package_name,
                    "package": package_name,
                    "component_info": component,
                    "suggested_drawable": entry["suggested_drawable"],
                    "icon_included": False,
                    "requests": 0,
                    "sources": [],
                }
                merged[component] = record
            record["requests"] = int(record["requests"]) + 1
            record["sources"].append(source)  # type: ignore[union-attr]
            if entry["suggested_drawable"] in icons:
                record["icon_included"] = True

    records: list[dict[str, object]] = []
    for component, record in merged.items():
        package_name = str(record["package"])
        covered_by = by_component.get(component, "")
        if covered_by:
            status = "already-covered"
            drawable = covered_by
            reason = "exact component already mapped"
        else:
            status = "ready-to-map"
            package_hits = by_package.get(package_name) or []
            base = re.sub(r"[^a-z0-9_]", "", str(record["suggested_drawable"]).lower())
            if package_hits:
                drawable = package_hits[0][1]
                reason = f"new launcher activity; {package_name} already uses {drawable}"
            elif base in existing_by_base:
                drawable = existing_by_base[base]
                reason = f"existing artwork matches the requested name '{base}'"
            else:
                drawable = "TODO_DRAWABLE"
                reason = "needs new artwork"
        records.append(
            {
                **record,
                "status": status,
                "covered_by": f"{component} -> {covered_by}" if covered_by else "",
                "candidate_drawable": drawable,
                "candidate_reason": reason,
                "candidate_appfilter_item": "" if covered_by else _af_item(drawable, component).strip(),
                # Keys match the icon request form's field labels.
                "request_record": {
                    "App name": str(record["app_name"]),
                    "Package name or ComponentInfo (optional)": component,
                    "Anything else": "Imported from an in-app request email.",
                },
            }
        )
    order = {"ready-to-map": 0, "already-covered": 1}
    return sorted(
        records,
        key=lambda item: (order.get(str(item["status"]), 2), -int(item["requests"]), str(item["app_name"]).lower()),
    )


def _coverage_local_evidence(
    package_name: str,
    components: set[str],
    by_component: dict[str, str],
    by_package: dict[str, list[tuple[str, str]]],
) -> str:
    for component in sorted(components):
        drawable = by_component.get(component)
        if drawable:
            return f"{component} -> {drawable}"
    mappings = by_package.get(package_name) or []
    if mappings:
        component, drawable = mappings[0]
        return f"{component} -> {drawable}"
    return ""


def _coverage_score(candidate: dict[str, object]) -> int:
    requests = candidate["requests"]  # type: ignore[index]
    source_counts = candidate["source_counts"]  # type: ignore[index]
    components = candidate["components"]  # type: ignore[index]
    request_count = len(requests)
    public_source_count = len(source_counts)
    public_component_count = sum(int(count) for count in source_counts.values())  # type: ignore[union-attr]
    score = request_count * 50
    score += public_source_count * 18
    score += min(public_component_count, 20) * 2
    if request_count and public_source_count:
        score += 15
    if candidate.get("existing_drawable"):
        score += 6
    if len(components) > 1:
        score += min(len(components) - 1, 10)
    return score


def _coverage_component_guess(candidate: dict[str, object]) -> str:
    components = sorted(candidate["components"])  # type: ignore[index]
    if components:
        suffix = f" (+{len(components) - 1} more)" if len(components) > 1 else ""
        return components[0] + suffix
    return "needs ComponentInfo"


def _coverage_signal_summary(candidate: dict[str, object]) -> str:
    parts: list[str] = []
    requests = sorted(int(number) for number in candidate["requests"])  # type: ignore[index]
    if requests:
        parts.append("requests " + ",".join(f"#{number}" for number in requests))
    source_counts = candidate["source_counts"]  # type: ignore[index]
    for source, count in sorted(source_counts.items()):  # type: ignore[union-attr]
        parts.append(f"{source} x{count}")
    return "; ".join(parts) or "none"


def _coverage_build_candidates(
    signals: list[dict[str, object]],
    by_component: dict[str, str],
    by_package: dict[str, list[tuple[str, str]]],
) -> tuple[list[dict[str, object]], int]:
    existing_by_base = _coverage_existing_drawables_by_base()
    candidates: dict[str, dict[str, object]] = {}

    for signal in signals:
        package_name = str(signal.get("package") or "")
        if not package_name:
            continue
        candidate = candidates.setdefault(
            package_name,
            {
                "package": package_name,
                "titles": set(),
                "components": set(),
                "drawables": set(),
                "requests": set(),
                "request_urls": [],
                "source_counts": {},
                "covered_by": "",
                "existing_drawable": "",
                "score": 0,
            },
        )
        title = str(signal.get("title") or "")
        component = str(signal.get("component") or "")
        drawable = str(signal.get("drawable") or "")
        if title:
            candidate["titles"].add(title)  # type: ignore[union-attr]
        if component:
            candidate["components"].add(component)  # type: ignore[union-attr]
        if drawable:
            candidate["drawables"].add(drawable)  # type: ignore[union-attr]

        if signal.get("kind") == "request":
            number = int(signal.get("number") or 0)
            if number:
                candidate["requests"].add(number)  # type: ignore[union-attr]
            url = str(signal.get("url") or "")
            if url:
                candidate["request_urls"].append(url)  # type: ignore[union-attr]
        else:
            source = str(signal.get("source") or "public")
            source_counts = candidate["source_counts"]  # type: ignore[index]
            source_counts[source] = int(source_counts.get(source, 0)) + 1  # type: ignore[union-attr]

    covered_count = 0
    for candidate in candidates.values():
        package_name = str(candidate["package"])
        components = candidate["components"]  # type: ignore[index]
        covered_by = _coverage_local_evidence(package_name, components, by_component, by_package)  # type: ignore[arg-type]
        candidate["covered_by"] = covered_by
        if covered_by:
            covered_count += 1

        for key in _coverage_candidate_keys(candidate):
            existing = existing_by_base.get(key)
            if existing:
                candidate["existing_drawable"] = existing
                break
        candidate["score"] = _coverage_score(candidate)

    ordered = sorted(
        candidates.values(),
        key=lambda item: (-int(item["score"]), str(item["package"])),
    )
    return ordered, covered_count


def cmd_request_audit(args: argparse.Namespace) -> int:
    errors: list[str] = []
    if args.input:
        try:
            raw_issues = _load_issues_from_file(_repo_relative_path(args.input))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"request audit: cannot read input: {exc}", file=sys.stderr)
            return 1
        source = args.input
    else:
        raw_issues = _fetch_icon_request_issues(args.repo, errors)
        source = f"GitHub {args.repo} open icon-request issues"

    if errors:
        print("request audit: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    appfilter = _read(APPFILTER_RES)
    by_component, by_package = _af_component_index(appfilter)
    requests = [
        _normalize_issue(issue)
        for issue in raw_issues
        if _is_icon_request(issue) or args.input
    ]

    groups: dict[str, list[dict[str, object]]] = {}
    for request in requests:
        key = str(request.get("component") or request.get("package") or request.get("title") or request.get("number"))
        groups.setdefault(key, []).append(request)

    already_covered: list[tuple[dict[str, object], str]] = []
    needs_component: list[dict[str, object]] = []
    ready: list[dict[str, object]] = []
    system_apps: list[dict[str, object]] = []
    malformed: list[dict[str, object]] = []

    for request in requests:
        package_name = str(request.get("package") or "")
        component = str(request.get("component") or "")
        if component and component in by_component:
            already_covered.append((request, f"{component} -> {by_component[component]}"))
        elif package_name and package_name in by_package:
            component_hit, drawable = by_package[package_name][0]
            already_covered.append((request, f"{component_hit} -> {drawable}"))
        elif component:
            ready.append(request)
        elif ANDROID_PACKAGE_RE.match(package_name):
            needs_component.append(request)
        elif request.get("source") == "system" and str(request.get("device") or "").strip():
            # No package yet, but brand and model say which stock app to look up.
            system_apps.append(request)
        else:
            malformed.append(request)

    duplicates = {
        key: values
        for key, values in groups.items()
        if key and len(values) > 1
    }

    def issue_label(issue: dict[str, object]) -> str:
        number = int(issue.get("number") or 0)
        app_name = str(issue.get("app_name") or issue.get("title") or "Unknown app")
        package_name = str(issue.get("package") or "no package")
        return f"#{number} {app_name} ({package_name})"

    print("icon request audit")
    print(f"  source: {source}")
    print(f"  requests: {len(requests)}")
    print(f"  already-covered: {len(already_covered)}")
    print(f"  duplicate groups: {len(duplicates)}")
    print(f"  needs ComponentInfo: {len(needs_component)}")
    print(f"  ready to map: {len(ready)}")
    print(f"  system apps by phone model: {len(system_apps)}")
    print(f"  malformed: {len(malformed)}")

    if already_covered:
        print("\nAlready covered")
        for request, evidence in already_covered:
            print(f"  - {issue_label(request)}: {evidence}")

    if duplicates:
        print("\nDuplicate request groups")
        for key, values in sorted(duplicates.items()):
            joined = ", ".join(f"#{int(item.get('number') or 0)}" for item in values)
            print(f"  - {key}: {joined}")

    if needs_component:
        print("\nNeeds ComponentInfo")
        for request in needs_component:
            print(f"  - {issue_label(request)}")

    if ready:
        print("\nReady to map")
        for request in ready:
            print(f"  - {issue_label(request)}: {request['component']}")

    if system_apps:
        print("\nSystem apps by phone model")
        for request in system_apps:
            print(f"  - {issue_label(request)}: {request['device']}")

    if malformed:
        print("\nMalformed request forms")
        for request in malformed:
            print(f"  - {issue_label(request)}")

    return 0


def cmd_package_inventory_import(args: argparse.Namespace) -> int:
    input_path = _repo_relative_path(args.input)
    try:
        records, source_format = _inventory_load(input_path)
    except OSError as exc:
        print(f"package inventory import: cannot read input: {exc}", file=sys.stderr)
        return 1

    appfilter = _read(APPFILTER_RES)
    by_component, by_package = _af_component_index(appfilter)
    classified = _inventory_classify_records(records, by_component, by_package)
    if not args.include_covered:
        classified = [record for record in classified if record["status"] != "covered"]

    status_counts: dict[str, int] = {}
    for record in classified:
        status = str(record["status"])
        status_counts[status] = status_counts.get(status, 0) + 1

    payload = {
        "schema": 1,
        "source": str(input_path),
        "source_format": source_format,
        "network": False,
        "input_records": len(records),
        "emitted_records": len(classified),
        "status_counts": status_counts,
        "records": classified,
    }

    if args.json_output:
        output_path = _repo_relative_path(args.json_output)
        _write(output_path, json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        print(f"package inventory import: wrote {_display_path(output_path)}")

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
        return 0

    rows = classified[: max(1, int(args.limit))]
    print("package inventory import")
    print(f"  source: {_display_path(input_path)} ({source_format})")
    print("  network upload: disabled")
    print(f"  parsed records: {len(records)}")
    print(f"  emitted records: {len(classified)}")
    print(
        "  statuses: "
        + ", ".join(f"{status}={count}" for status, count in sorted(status_counts.items()))
        if status_counts
        else "  statuses: none"
    )

    if not rows:
        print("\nNo missing request records found.")
        return 0

    print("\nCandidate request records")
    for index, record in enumerate(rows, start=1):
        marker = " work-profile?" if record["work_profile_ambiguous"] else ""
        print(f"  {index:>2}. {record['app_name']} ({record['package']}) [{record['status']}]{marker}")
        if record["component_info"]:
            print(f"      component: {record['component_info']}")
        else:
            print("      component: needs ComponentInfo")
        if record["users"]:
            print("      users/profiles: " + ", ".join(str(user) for user in record["users"]))
        if record["candidate_appfilter_item"]:
            print(f"      appfilter: {record['candidate_appfilter_item']}")
        print(f"      issue fields: {record['request_record']}")
    if len(classified) > len(rows):
        print(f"  ... {len(classified) - len(rows)} more record(s); rerun with --limit {len(classified)} for all")
    return 0


def cmd_request_zip_import(args: argparse.Namespace) -> int:
    input_path = _repo_relative_path(args.input)
    try:
        sources = _request_zip_sources(input_path)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"request zip import: cannot read input: {exc}", file=sys.stderr)
        return 1

    by_component, by_package = _af_component_index(_read(APPFILTER_RES))
    records = _request_zip_records(sources, by_component, by_package, _coverage_existing_drawables_by_base())
    status_counts: dict[str, int] = {}
    for record in records:
        status = str(record["status"])
        status_counts[status] = status_counts.get(status, 0) + 1

    payload = {
        "schema": 1,
        "source": str(input_path),
        "network": False,
        "request_files": [source for source, _, _ in sources],
        "requested_components": len(records),
        "status_counts": status_counts,
        "records": records,
    }
    if args.json_output:
        output_path = _repo_relative_path(args.json_output)
        _write(output_path, json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        print(f"request zip import: wrote {_display_path(output_path)}")
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
        return 0

    print("request zip import")
    print(f"  source: {_display_path(input_path)} ({len(sources)} request file(s))")
    print("  network upload: disabled")
    print(f"  requested components: {len(records)}")
    for status in ("ready-to-map", "already-covered"):
        print(f"  {status}: {status_counts.get(status, 0)}")

    ready = [record for record in records if record["status"] == "ready-to-map"]
    covered = [record for record in records if record["status"] == "already-covered"]
    if ready:
        print("\nReady to map")
        for record in ready:
            extras = [f"{record['requests']} request(s)"]
            if record["icon_included"]:
                extras.append("icon included")
            print(f"  - {record['app_name']} ({record['package']}) [{', '.join(extras)}]")
            print(f"      appfilter: {record['candidate_appfilter_item']}")
            print(f"      why: {record['candidate_reason']}")
    if covered:
        print("\nAlready covered")
        for record in covered:
            print(f"  - {record['app_name']}: {record['covered_by']}")
    return 0


def cmd_coverage_gap(args: argparse.Namespace) -> int:
    errors: list[str] = []
    warnings: list[str] = []
    signals: list[dict[str, object]] = []

    if args.input:
        try:
            raw_issues = _load_issues_from_file(_repo_relative_path(args.input))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"coverage gap: cannot read issue input: {exc}", file=sys.stderr)
            return 1
        issue_source = args.input
    elif args.no_requests:
        raw_issues = []
        issue_source = "disabled"
    else:
        raw_issues = _fetch_icon_request_issues(args.repo, errors)
        issue_source = f"GitHub {args.repo} open icon-request issues"

    if errors:
        print("coverage gap: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    signals.extend(_coverage_issue_signals(raw_issues, include_all=bool(args.input)))

    source_specs: list[tuple[str, str]] = []
    if not args.no_public_sources:
        source_specs.extend((item["name"], item["url"]) for item in COVERAGE_GAP_PUBLIC_SOURCES)
    for spec in args.source:
        source_specs.append(_coverage_parse_source_spec(spec))

    loaded_sources: list[str] = []
    for name, locator in source_specs:
        try:
            content = _coverage_read_source(locator, args.timeout)
            parsed = _coverage_parse_appfilter_source(name, locator, content)
        except (OSError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
            message = f"{name}: {exc}"
            if args.strict_sources:
                print(f"coverage gap: source failed: {message}", file=sys.stderr)
                return 1
            warnings.append(message)
            continue
        signals.extend(parsed)
        loaded_sources.append(f"{name} ({len(parsed)} signal{'s' if len(parsed) != 1 else ''})")

    appfilter = _read(APPFILTER_RES)
    by_component, by_package = _af_component_index(appfilter)
    candidates, covered_count = _coverage_build_candidates(signals, by_component, by_package)
    missing = [candidate for candidate in candidates if not candidate.get("covered_by")]
    rows = candidates if args.include_covered else missing
    rows = rows[: max(1, args.top)]

    if args.json:
        payload = {
            "issue_source": issue_source,
            "loaded_sources": loaded_sources,
            "warnings": warnings,
            "local_covered_packages": len(by_package),
            "signals": len(signals),
            "candidate_count": len(candidates),
            "covered_candidate_count": covered_count,
            "missing_candidate_count": len(missing),
            "candidates": [
                {
                    "rank": index,
                    "score": int(candidate["score"]),
                    "package": candidate["package"],
                    "app_names": sorted(candidate["titles"]),  # type: ignore[arg-type]
                    "component_guess": _coverage_component_guess(candidate),
                    "existing_drawable": candidate.get("existing_drawable") or None,
                    "covered_by": candidate.get("covered_by") or None,
                    "signals": _coverage_signal_summary(candidate),
                    "request_urls": candidate["request_urls"],
                }
                for index, candidate in enumerate(rows, start=1)
            ],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0

    print("coverage gap score")
    print(f"  issue source: {issue_source}")
    print(f"  public sources loaded: {len(loaded_sources)} of {len(source_specs)}")
    for source in loaded_sources:
        print(f"    - {source}")
    print(f"  local packages covered: {len(by_package)}")
    print(f"  raw signals: {len(signals)}")
    print(f"  candidates: {len(candidates)} total, {len(missing)} missing, {covered_count} already covered")
    if warnings:
        print("  source warnings:")
        for warning in warnings:
            print(f"    - {warning}")

    if not rows:
        print("\nNo coverage gaps found from the selected sources.")
        return 0

    heading = "Top packages" if args.include_covered else "Top missing packages"
    print(f"\n{heading}")
    for index, candidate in enumerate(rows, start=1):
        titles = sorted(candidate["titles"])  # type: ignore[arg-type]
        title = titles[0] if titles else str(candidate["package"]).split(".")[-1]
        existing = str(candidate.get("existing_drawable") or "none")
        covered = str(candidate.get("covered_by") or "")
        print(f"  {index:>2}. score {int(candidate['score']):>3}  {candidate['package']}")
        print(f"      app: {title}")
        print(f"      component: {_coverage_component_guess(candidate)}")
        print(f"      existing drawable: {existing}")
        if covered:
            print(f"      covered by: {covered}")
        print(f"      signals: {_coverage_signal_summary(candidate)}")

    return 0
