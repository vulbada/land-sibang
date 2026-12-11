"""AI client supporting Gemini API Key (google-genai SDK) and Google Account CLI login (Antigravity CLI / Gemini CLI)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Iterator

from google import genai
from google.genai import types

from app.database import get_settings

NO_WINDOW_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

_AGY_MODELS_CACHE: tuple[float, list[dict[str, str]]] = (0.0, [])
_API_MODELS_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}

_DEFAULT_AGY_MODELS: list[dict[str, str]] = [
    {"id": "gemini-4-carbon-medium", "label": "Gemini 4 Carbon (Medium · 빠른 작성)"},
    {"id": "gemini-4-carbon-high", "label": "Gemini 4 Carbon (High)"},
    {"id": "gemini-4-neon-medium", "label": "Gemini 4 Neon (Medium · 고품질)"},
    {"id": "gemini-4-neon-high", "label": "Gemini 4 Neon (High · 최고품질)"},
]

_DEFAULT_API_MODELS: list[dict[str, str]] = [
    {"id": "gemini-3.1-pro-preview", "label": "Gemini 3.1 Pro (Preview)"},
    {"id": "gemini-3-pro-preview", "label": "Gemini 3 Pro (Preview)"},
    {"id": "gemini-3-flash-preview", "label": "Gemini 3 Flash (Preview)"},
    {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro (정밀 장문·고품질)"},
    {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash (속도·품질 균형 권장)"},
    {"id": "gemini-2.5-flash-lite", "label": "Gemini 2.5 Flash-Lite (초고속·경량)"},
    {"id": "gemini-2.0-flash", "label": "Gemini 2.0 Flash"},
    {"id": "gemini-2.0-flash-lite", "label": "Gemini 2.0 Flash-Lite"},
]

_EXCLUDED_API_MODEL_KEYWORDS = (
    "embedding",
    "imagen",
    "veo",
    "aqa",
    "lyria",
    "tts",
    "native-audio",
    "live-",
    "-live",
    "transcribe",
    "-image",
    "nano-banana",
    "robotics",
    "computer-use",
)


def find_agy_cli() -> str | None:
    """Locate the installed Google Antigravity CLI (`agy`) binary."""
    found = shutil.which("agy")
    if found:
        return found
    if os.name == "nt":
        candidate = Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe"
        if candidate.exists():
            return str(candidate)
    return None


def find_gemini_cli() -> str | None:
    """Locate the installed `@google/gemini-cli` (`gemini`) binary."""
    for name in ("gemini", "gemini.cmd"):
        found = shutil.which(name)
        if found:
            return found
    if os.name == "nt":
        candidate = Path.home() / "AppData" / "Roaming" / "npm" / "gemini.cmd"
        if candidate.exists():
            return str(candidate)
    return None


def list_agy_models(force_refresh: bool = False) -> list[dict[str, str]]:
    """Query available models from `agy models` with short in-memory caching."""
    global _AGY_MODELS_CACHE
    now = time.time()
    cached_ts, cached_list = _AGY_MODELS_CACHE
    if not force_refresh and cached_list and (now - cached_ts) < 300:
        return cached_list

    exe = find_agy_cli()
    if not exe:
        return list(_DEFAULT_AGY_MODELS)

    try:
        proc = subprocess.run(
            [exe, "models"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=NO_WINDOW_FLAGS,
        )
        models: list[dict[str, str]] = []
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                line = line.strip()
                if not line or line.lower().startswith("fetching"):
                    continue
                if "\t" in line:
                    mid, label = line.split("\t", 1)
                    mid = mid.strip()
                    label = label.strip()
                    if mid:
                        models.append({"id": mid, "label": label or mid})
        if models:
            _AGY_MODELS_CACHE = (now, models)
            return models
    except Exception:
        pass
    return list(_DEFAULT_AGY_MODELS)


def detect_cli_capabilities() -> dict[str, Any]:
    """Inspect local CLI tools for Google Account sign-in mode."""
    agy_path = find_agy_cli()
    gemini_path = find_gemini_cli()
    agy_models = list_agy_models() if agy_path else list(_DEFAULT_AGY_MODELS)
    return {
        "agy_cli": {
            "installed": bool(agy_path),
            "path": agy_path or "",
            "models": agy_models,
            "recommended": True,
            "note": (
                "설치됨 — 구글 계정 로그인으로 API Key 없이 바로 사용 가능"
                if agy_path
                else "미설치 — Antigravity CLI(agy)를 설치하고 구글 계정으로 로그인하세요."
            ),
        },
        "gemini_cli": {
            "installed": bool(gemini_path),
            "path": gemini_path or "",
            "recommended": False,
            "note": (
                "설치됨 — Google Workspace / Enterprise Code Assist 계정 전용 (개인 계정은 Antigravity CLI 사용)"
                if gemini_path
                else "미설치 — 기업/Workspace용 Gemini CLI가 설치되어 있지 않습니다."
            ),
        },
    }


def launch_cli_login_terminal(mode: str = "agy_cli") -> dict[str, Any]:
    """Open an interactive terminal window so the user can complete Google OAuth sign-in."""
    exe = find_agy_cli() if mode == "agy_cli" else find_gemini_cli()
    label = "Antigravity CLI (agy)" if mode == "agy_cli" else "Gemini CLI (gemini)"
    if not exe:
        return {
            "ok": False,
            "message": f"{label}가 PC에 설치되어 있지 않습니다.",
        }
    try:
        if os.name == "nt":
            subprocess.Popen(
                ["cmd.exe", "/c", "start", "", "cmd.exe", "/k", f'"{exe}"'],
                cwd=tempfile.gettempdir(),
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
        else:
            subprocess.Popen([exe], cwd=tempfile.gettempdir())
        return {
            "ok": True,
            "message": f"{label} 로그인 터미널을 열었습니다. 터미널 안내에 따라 Google 계정 로그인을 완료한 뒤 [연결 테스트]를 눌러 주세요.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "message": f"터미널 실행 실패: {exc}",
        }


def is_fatal_auth_error(exc: Exception) -> bool:
    """Return True if an exception indicates invalid/unauthorized credentials, missing CLI, or deprecated auth."""
    msg = str(exc).upper()
    return any(
        token in msg
        for token in (
            "401",
            "403",
            "UNAUTHENTICATED",
            "API_KEY_INVALID",
            "API KEY NOT VALID",
            "PERMISSION_DENIED",
            "INVALID_ARGUMENT",
            "NO LONGER SUPPORTED",
            "NOT INSTALLED",
            "설치되어 있지 않습니다",
            "로그인",
            "지원 종료",
        )
    )


def _compose_cli_prompt(prompt: str, system_instruction: str = "", max_chars: int = 24000) -> str:
    """Assemble a single self-contained text-only prompt safe for Windows CLI argument length limits."""
    guard = (
        "[실행 규칙]\n"
        "- 어떠한 도구(파일 읽기/쓰기, 터미널 실행, 웹 검색 등)도 절대 호출하지 마세요.\n"
        "- 서두 인사말이나 메타 설명 없이 요청된 최종 결과 텍스트(마크다운)만 즉시 출력하세요."
    )
    parts = [guard]
    if system_instruction.strip():
        parts.append(f"[시스템 지침]\n{system_instruction.strip()}")
    parts.append(f"[작성 요청]\n{prompt.strip()}")
    combined = "\n\n".join(parts)
    if len(combined) <= max_chars:
        return combined
    # Preserve system/header instructions and the final output-format section while trimming middle reference excerpt
    head_len = int(max_chars * 0.62)
    tail_len = max_chars - head_len - 60
    return f"{combined[:head_len]}\n\n... (CLI 입력 길이 제한으로 중간 참조 일부 생략) ...\n\n{combined[-tail_len:]}"


def _api_model_sort_key(item: dict[str, str]) -> tuple[int, float, int, int, str]:
    """Sort Gemini API models: Gemini before Gemma, newest version first, stable before preview/exp."""
    mid = item["id"].lower()
    family_rank = 0 if mid.startswith("gemini-") else 1
    m_ver = re.search(r"gemini-(\d+(?:\.\d+)?)", mid)
    ver_num = float(m_ver.group(1)) if m_ver else 0.0
    is_unstable = 1 if any(tag in mid for tag in ("preview", "exp", "latest", "thinking", "-001", "-002")) else 0
    if "pro" in mid:
        tier = 0
    elif "flash-lite" in mid:
        tier = 2
    elif "flash" in mid:
        tier = 1
    else:
        tier = 3
    return (family_rank, -ver_num, is_unstable, tier, mid)


def list_api_models(api_key: str | None = None, force_refresh: bool = False) -> dict[str, Any]:
    """Fetch ALL generative Gemini API models available to the given (or saved) API key."""
    key = (api_key if api_key is not None else get_settings().get("api_key", "")).strip()
    if not key:
        return {
            "models": list(_DEFAULT_API_MODELS),
            "source": "fallback",
            "error": "",
        }

    cache_key = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    now = time.time()
    cached = _API_MODELS_CACHE.get(cache_key)
    if not force_refresh and cached and (now - cached[0]) < 300:
        return {"models": list(cached[1]), "source": "live", "error": ""}

    try:
        client = genai.Client(api_key=key)
        discovered: list[dict[str, str]] = []
        seen_ids: set[str] = set()
        for m in client.models.list():
            raw_name = str(getattr(m, "name", "") or "").strip()
            mid = raw_name[7:] if raw_name.startswith("models/") else raw_name
            if not mid or mid in seen_ids:
                continue
            low = mid.lower()
            if not (low.startswith("gemini-") or low.startswith("gemma-")):
                continue
            if any(bad in low for bad in _EXCLUDED_API_MODEL_KEYWORDS):
                continue
            actions = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or []
            if actions and not any("generatecontent" in str(a).lower() for a in actions):
                continue
            display = str(getattr(m, "display_name", "") or "").strip() or mid
            desc = str(getattr(m, "description", "") or "").strip()
            discovered.append({"id": mid, "label": display, "description": desc[:120]})
            seen_ids.add(mid)

        if discovered:
            discovered.sort(key=_api_model_sort_key)
            _API_MODELS_CACHE[cache_key] = (now, discovered)
            return {"models": discovered, "source": "live", "error": ""}
    except Exception as exc:
        return {
            "models": list(_DEFAULT_API_MODELS),
            "source": "fallback",
            "error": str(exc),
        }

    return {"models": list(_DEFAULT_API_MODELS), "source": "fallback", "error": ""}


def resolve_api_model(api_key: str, model_name: str) -> str:
    """Resolve `auto` (or CLI-only model IDs) to the best available Gemini API model without overriding valid selections."""
    m = (model_name or "").strip()
    is_cli_only = (
        m.startswith(("claude-", "gemini-pro-orchestrator"))
        or m.endswith(("-low", "-medium", "-high", "-xhigh"))
    )
    needs_auto = not m or m.lower() == "auto" or is_cli_only
    if not needs_auto:
        return m

    info = list_api_models(api_key, force_refresh=False)
    avail = [item["id"] for item in info["models"]]
    avail_set = set(avail)
    if m and not (m.lower() == "auto") and m in avail_set:
        return m
    preferred_order = (
        "gemini-4-carbon",
        "gemini-4-hydrogen",
        "gemini-4-neon",
        "gemini-4-argon",
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-2.5-flash",
        "gemini-3-flash-preview",
        "gemini-2.5-pro",
        "gemini-3.1-pro-preview",
        "gemini-3-pro-preview",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
    )
    for cand in preferred_order:
        if cand in avail_set:
            return cand
    for mid in avail:
        if mid.startswith("gemini-"):
            return mid
    return "gemini-2.5-flash"


def _resolve_agy_model(model_name: str) -> str:
    """Resolve an Antigravity CLI compatible model ID (auto-mapping `auto` or API-only names)."""
    m = (model_name or "").strip()
    avail = [item["id"] for item in list_agy_models()]
    if m and m.lower() != "auto" and m in set(avail):
        return m
    if not m or m.lower() == "auto" or not m.endswith(("-low", "-medium", "-high", "-xhigh")):
        for cand in ("gemini-4-carbon-medium", "gemini-4-neon-medium", "gemini-4-carbon-high"):
            if cand in avail:
                return cand
        return avail[0] if avail else "gemini-4-carbon-medium"
    return m


class GeminiClient:
    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        auth_mode: str | None = None,
    ):
        settings = get_settings()
        self.auth_mode = (auth_mode or settings.get("auth_mode") or "api_key").strip()
        if self.auth_mode not in ("api_key", "agy_cli", "gemini_cli"):
            self.auth_mode = "api_key"
        self.api_key = (api_key if api_key is not None else settings["api_key"]).strip()
        self.model_name = (model_name or settings["model_name"] or "gemini-2.5-flash").strip()

    @property
    def available(self) -> bool:
        if self.auth_mode == "agy_cli":
            return bool(find_agy_cli())
        if self.auth_mode == "gemini_cli":
            return bool(find_gemini_cli())
        return bool(self.api_key)

    @property
    def vision_available(self) -> bool:
        """Multimodal PDF Vision works with either Antigravity CLI (Google account) or a Gemini API Key."""
        if self.auth_mode == "agy_cli" and find_agy_cli():
            return True
        return bool(self.api_key)

    def _client(self) -> genai.Client:
        if not self.api_key:
            raise RuntimeError("Gemini API Key가 설정되지 않았습니다. 설정 화면 또는 .env에 GEMINI_API_KEY를 입력해 주세요.")
        return genai.Client(api_key=self.api_key)

    def _stream_via_agy_cli(self, prompt: str, system_instruction: str = "") -> Iterator[str]:
        exe = find_agy_cli()
        if not exe:
            raise RuntimeError("Antigravity CLI(agy)가 설치되어 있지 않습니다. 설치 후 구글 계정으로 로그인해 주세요.")

        agy_model = _resolve_agy_model(self.model_name)
        full_prompt = _compose_cli_prompt(prompt, system_instruction, max_chars=24000)
        cmd = [
            exe,
            "--disable-slash-commands",
            "--output-format",
            "stream-json",
            "--model",
            agy_model,
            "-p",
            full_prompt,
        ]

        proc = subprocess.Popen(
            cmd,
            cwd=tempfile.gettempdir(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=NO_WINDOW_FLAGS,
        )
        yielded_any = False
        final_error = ""
        try:
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                ev_type = ev.get("event")
                if ev_type == "step_update":
                    su = ev.get("step_update") or {}
                    if su.get("step_type") == "agent_response":
                        delta = su.get("text_delta") or ""
                        if delta:
                            yielded_any = True
                            yield delta
                elif ev_type == "result":
                    res = ev.get("result") or {}
                    status = str(res.get("status") or "").upper()
                    if status and status != "SUCCESS":
                        final_error = str(res.get("error") or f"Antigravity CLI 오류 ({status})")
                    elif not yielded_any and res.get("response"):
                        yielded_any = True
                        yield str(res["response"])
            rc = proc.wait(timeout=180)
            stderr_txt = (proc.stderr.read() if proc.stderr else "").strip()
            if final_error:
                raise RuntimeError(final_error)
            if rc != 0 and not yielded_any:
                raise RuntimeError(stderr_txt or f"Antigravity CLI 실행 실패 (종료코드 {rc})")
        finally:
            if proc.poll() is None:
                proc.kill()

    def _stream_via_gemini_cli(self, prompt: str, system_instruction: str = "") -> Iterator[str]:
        exe = find_gemini_cli()
        if not exe:
            raise RuntimeError("Gemini CLI(gemini)가 설치되어 있지 않습니다.")

        full_prompt = _compose_cli_prompt(prompt, system_instruction, max_chars=48000)
        cmd = [exe, "-o", "stream-json"]
        if (
            self.model_name
            and self.model_name.lower() != "auto"
            and not self.model_name.startswith(("gemini-4-", "claude-"))
        ):
            cmd.extend(["-m", self.model_name])
        cmd.extend(["-p", "위 입력에 따라 요청된 최종 마크다운 본문만 출력하세요."])

        proc = subprocess.Popen(
            cmd,
            cwd=tempfile.gettempdir(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=NO_WINDOW_FLAGS,
        )
        try:
            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(full_prompt)
            proc.stdin.close()

            yielded_any = False
            auth_prompt_detected = False
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                low_line = line.lower()
                if any(
                    marker in low_line
                    for marker in (
                        "opening authentication page",
                        "do you want to continue?",
                        "please visit the following url",
                        "please set an auth method",
                        "waiting for authentication",
                    )
                ):
                    auth_prompt_detected = True
                    continue
                try:
                    ev = json.loads(line)
                    # Handle gemini-cli stream-json message/delta formats
                    txt = ""
                    if isinstance(ev, dict):
                        if ev.get("type") == "message" and ev.get("role") == "assistant":
                            txt = str(ev.get("content") or "")
                        elif ev.get("text_delta"):
                            txt = str(ev["text_delta"])
                        elif ev.get("response"):
                            txt = str(ev["response"])
                    if txt:
                        yielded_any = True
                        yield txt
                except json.JSONDecodeError:
                    # Ignore non-JSON CLI status banners/prompts in stream-json mode
                    continue

            rc = proc.wait(timeout=180)
            stderr_txt = (proc.stderr.read() if proc.stderr else "").strip()
            if "no longer supported for Gemini Code Assist for individuals" in stderr_txt:
                raise RuntimeError(
                    "개인 구글 계정은 구버전 Gemini CLI 지원이 종료되었습니다. "
                    "설정 화면에서 '구글 계정 로그인 (Antigravity CLI)' 또는 'Gemini API Key 직접 연결'을 선택해 주세요."
                )
            if auth_prompt_detected and not yielded_any:
                raise RuntimeError(
                    "Gemini CLI 브라우저 로그인이 완료되지 않았습니다. "
                    "개인 구글 계정은 왼쪽 '구글 계정 로그인 (Antigravity CLI)'를, AI Studio 키는 'Gemini API Key 직접 연결'을 선택해 주세요."
                )
            if rc != 0 and not yielded_any:
                raise RuntimeError(stderr_txt or f"Gemini CLI 실행 실패 (종료코드 {rc})")
        finally:
            if proc.poll() is None:
                proc.kill()

    def generate_text(self, prompt: str, system_instruction: str = "", temperature: float = 0.25) -> str:
        if self.auth_mode in ("agy_cli", "gemini_cli"):
            return "".join(self.stream_text(prompt, system_instruction=system_instruction, temperature=temperature)).strip()
        client = self._client()
        target_model = resolve_api_model(self.api_key, self.model_name)
        config = types.GenerateContentConfig(
            system_instruction=system_instruction or None,
            temperature=temperature,
        )
        resp = client.models.generate_content(
            model=target_model,
            contents=prompt,
            config=config,
        )
        return (resp.text or "").strip()

    def stream_text(self, prompt: str, system_instruction: str = "", temperature: float = 0.25) -> Iterator[str]:
        if self.auth_mode == "agy_cli":
            yield from self._stream_via_agy_cli(prompt, system_instruction=system_instruction)
            return
        if self.auth_mode == "gemini_cli":
            yield from self._stream_via_gemini_cli(prompt, system_instruction=system_instruction)
            return

        client = self._client()
        target_model = resolve_api_model(self.api_key, self.model_name)
        config = types.GenerateContentConfig(
            system_instruction=system_instruction or None,
            temperature=temperature,
        )
        for chunk in client.models.generate_content_stream(
            model=target_model,
            contents=prompt,
            config=config,
        ):
            if chunk.text:
                yield chunk.text

    def test_connection(self) -> dict[str, Any]:
        """Verify selected AI auth mode (API key or Google Account CLI) connectivity."""
        if self.auth_mode == "agy_cli":
            exe = find_agy_cli()
            agy_model = _resolve_agy_model(self.model_name)
            if not exe:
                return {
                    "ok": False,
                    "model": agy_model,
                    "resolved_model": agy_model,
                    "message": "Antigravity CLI(agy)가 설치되어 있지 않습니다.",
                }
            try:
                out = self.generate_text("Reply with exactly one word: OK")
                if out:
                    auto_note = f"자동 선택 → {agy_model}" if self.model_name.lower() == "auto" else f"사용 모델: {agy_model}"
                    return {
                        "ok": True,
                        "model": self.model_name,
                        "resolved_model": agy_model,
                        "message": f"구글 계정 로그인(Antigravity CLI) 연결 성공! ({auto_note})",
                    }
                return {
                    "ok": False,
                    "model": self.model_name,
                    "resolved_model": agy_model,
                    "message": "Antigravity CLI 응답이 비어 있습니다. 구글 계정 로그인 상태를 확인해 주세요.",
                }
            except Exception as exc:
                return {
                    "ok": False,
                    "model": self.model_name,
                    "resolved_model": agy_model,
                    "message": f"Antigravity CLI 연결 실패: {exc}",
                }

        if self.auth_mode == "gemini_cli":
            exe = find_gemini_cli()
            if not exe:
                return {
                    "ok": False,
                    "model": self.model_name,
                    "message": "Gemini CLI(gemini)가 설치되어 있지 않습니다.",
                }
            try:
                out = self.generate_text("Reply with exactly one word: OK")
                if out and "OK" in out.upper():
                    return {
                        "ok": True,
                        "model": self.model_name,
                        "resolved_model": self.model_name,
                        "message": f"Gemini CLI 연결 성공! (모델: {self.model_name})",
                    }
                return {
                    "ok": False,
                    "model": self.model_name,
                    "message": "Gemini CLI에서 정상 응답을 받지 못했습니다. (개인 계정은 '구글 계정 로그인 (Antigravity CLI)'를 선택해 주세요.)",
                }
            except Exception as exc:
                return {
                    "ok": False,
                    "model": self.model_name,
                    "message": f"Gemini CLI 연결 실패: {exc}",
                }

        # Default: Gemini API Key mode
        if not self.api_key:
            return {
                "ok": False,
                "model": self.model_name,
                "message": "Gemini API Key가 설정되어 있지 않습니다.",
            }
        try:
            listed = list_api_models(self.api_key, force_refresh=True)
            if listed["source"] != "live" and listed["error"]:
                return {
                    "ok": False,
                    "model": self.model_name,
                    "available_models": listed["models"],
                    "message": f"Gemini API 연결 실패: {listed['error']}",
                }
            resolved = resolve_api_model(self.api_key, self.model_name)
            client = self._client()
            model_info = client.models.get(model=resolved)
            display = getattr(model_info, "display_name", "") or resolved
            is_auto = self.model_name.lower() == "auto"
            detail = (
                f"자동 선택 → {display} ({resolved}) · 전체 {len(listed['models'])}개 모델 사용 가능"
                if is_auto
                else f"{display} ({resolved}) · 전체 {len(listed['models'])}개 모델 사용 가능"
            )
            return {
                "ok": True,
                "model": self.model_name,
                "resolved_model": resolved,
                "available_models": listed["models"],
                "message": f"Gemini API 연결 성공! ({detail})",
            }
        except Exception as exc:
            return {
                "ok": False,
                "model": self.model_name,
                "message": f"Gemini API 연결 실패: {exc}",
            }

    def _analyze_images_via_agy_cli(self, images_png: list[bytes], prompt: str) -> str:
        """Analyze rendered PDF/drawing PNG pages via Antigravity CLI using an isolated temp folder."""
        exe = find_agy_cli()
        if not exe:
            raise RuntimeError("Antigravity CLI(agy)가 설치되어 있지 않습니다.")

        agy_model = _resolve_agy_model(self.model_name)
        tmp_dir = Path(tempfile.mkdtemp(prefix="landscape_vision_"))
        try:
            img_paths: list[str] = []
            for idx, img_bytes in enumerate(images_png, start=1):
                p = tmp_dir / f"page_{idx:02d}.png"
                p.write_bytes(img_bytes)
                img_paths.append(str(p))

            files_list = "\n".join(f"- {p}" for p in img_paths)
            full_prompt = (
                "[실행 규칙]\n"
                "- 아래 지정된 임시 PNG 이미지 파일들만 `view_file` 도구로 확인하고, 다른 파일 읽기/쓰기나 명령 실행은 절대 하지 마세요.\n"
                "- 이미지들을 모두 확인한 뒤 요청된 분석 결과를 한국어 마크다운 텍스트와 표로 출력하세요.\n\n"
                f"[판독할 도면 이미지 파일 목록 ({len(img_paths)}쪽)]\n"
                f"{files_list}\n\n"
                f"[분석 요청]\n{prompt}"
            )
            cmd = [
                exe,
                "--disable-slash-commands",
                "--dangerously-skip-permissions",
                "--output-format",
                "json",
                "--model",
                agy_model,
                "-p",
                full_prompt,
            ]
            proc = subprocess.run(
                cmd,
                cwd=str(tmp_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
                creationflags=NO_WINDOW_FLAGS,
            )
            raw_out = (proc.stdout or "").strip()
            if raw_out:
                try:
                    data = json.loads(raw_out)
                    status = str(data.get("status") or "").upper()
                    if status == "SUCCESS" and data.get("response"):
                        return str(data["response"]).strip()
                    if data.get("error"):
                        raise RuntimeError(str(data["error"]))
                except json.JSONDecodeError:
                    if proc.returncode == 0:
                        return raw_out
            stderr_txt = (proc.stderr or "").strip()
            raise RuntimeError(stderr_txt or f"Antigravity CLI 도면 Vision 판독 실패 (종료코드 {proc.returncode})")
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def analyze_images(self, images_png: list[bytes], prompt: str) -> str:
        if self.auth_mode == "agy_cli" and find_agy_cli():
            return self._analyze_images_via_agy_cli(images_png, prompt)
        if not self.api_key:
            raise RuntimeError(
                "스캔 도면 PDF의 Vision 판독은 구글 계정 로그인(Antigravity CLI) 또는 Gemini API Key가 필요합니다."
            )
        client = self._client()
        parts: list[types.Part | str] = [prompt]
        for img_bytes in images_png:
            parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/png"))
        vision_model = resolve_api_model(self.api_key, self.model_name)
        resp = client.models.generate_content(
            model=vision_model,
            contents=parts,
            config=types.GenerateContentConfig(temperature=0.2),
        )
        return (resp.text or "").strip()
