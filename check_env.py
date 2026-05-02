"""LaTeX レポートテンプレート用 環境診断スクリプト。

WSL (Ubuntu) を主想定。macOS / Windows ネイティブも検出してメッセージ調整。

Usage::

    python3 check_env.py              # 通常診断
    python3 check_env.py --json       # 機械可読出力
    python3 check_env.py --strict     # WARN も失敗扱い
    python3 check_env.py --fix        # 不足分のインストールを実行 (要確認)
    python3 check_env.py --fix --yes  # 確認スキップ
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, field, asdict
from typing import Literal, Optional

sys.stdout.reconfigure(line_buffering=True)


# --------------------------------------------------------------------------
# 定義: プラットフォーム + 修復コマンド
# --------------------------------------------------------------------------


Status = Literal["OK", "WARN", "MISSING"]
Platform = Literal["wsl", "linux", "darwin", "windows", "unknown"]


def detect_platform() -> Platform:
    s = platform.system().lower()
    if s == "linux":
        try:
            with open("/proc/version", "r", encoding="utf-8", errors="ignore") as f:
                v = f.read().lower()
                if "microsoft" in v or "wsl" in v:
                    return "wsl"
        except OSError:
            pass
        return "linux"
    if s == "darwin":
        return "darwin"
    if s == "windows":
        return "windows"
    return "unknown"


# .sty ファイル → そのファイルが含まれる apt / tlmgr パッケージ名
APT_PACKAGE_MAP: dict[str, str] = {
    # foundational
    "geometry": "texlive-latex-base",
    "fancyhdr": "texlive-latex-base",
    "array": "texlive-latex-base",
    "tocloft": "texlive-latex-recommended",
    "hyperref": "texlive-latex-base",
    "xcolor": "texlive-latex-recommended",
    "fontspec": "texlive-luatex",
    "luatexja": "texlive-lang-japanese",
    "luatexja-fontspec": "texlive-lang-japanese",
    # math + figures + science
    "amsmath": "texlive-latex-base",
    "amssymb": "texlive-latex-base",
    "amsfonts": "texlive-fonts-recommended",
    "mathtools": "texlive-latex-recommended",
    "siunitx": "texlive-science",
    "graphicx": "texlive-latex-base",
    "float": "texlive-latex-base",
    "multicol": "texlive-latex-base",
    "algorithm2e": "texlive-science",
    # optional
    "minted": "texlive-latex-extra",
    "listings": "texlive-latex-recommended",
    "pdfpages": "texlive-latex-recommended",
    "mdframed": "texlive-latex-extra",
    "media9": "texlive-latex-extra",
}

TLMGR_PACKAGE_MAP: dict[str, str] = {pkg: pkg for pkg in APT_PACKAGE_MAP}

FOUNDATIONAL_PACKAGES = [
    "geometry", "luatexja", "luatexja-fontspec", "fontspec",
    "fancyhdr", "hyperref", "xcolor", "array", "tocloft",
]
SCIENCE_PACKAGES = [
    "amsmath", "amssymb", "amsfonts", "mathtools", "siunitx",
    "graphicx", "float", "multicol", "algorithm2e",
]
OPTIONAL_PACKAGES = [
    "minted", "listings", "pdfpages", "mdframed", "media9",
]


# --------------------------------------------------------------------------
# データ型
# --------------------------------------------------------------------------


@dataclass
class CheckResult:
    name: str
    status: Status
    detail: str
    fix_hint: Optional[str] = None  # 「これをインストールせよ」を機械可読で


@dataclass
class CheckCategory:
    title: str
    results: list[CheckResult] = field(default_factory=list)

    def status_counts(self) -> dict[Status, int]:
        c: dict[Status, int] = {"OK": 0, "WARN": 0, "MISSING": 0}
        for r in self.results:
            c[r.status] += 1
        return c


# --------------------------------------------------------------------------
# 個別チェック関数 (純関数。副作用は subprocess の実行のみ)
# --------------------------------------------------------------------------


def _run(cmd: list[str], timeout: int = 5) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
        )
        return proc.returncode, (proc.stdout + proc.stderr).strip()
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return -1, "(timeout)"


def check_command(name: str, version_args: list[str] | None = None) -> CheckResult:
    """PATH 上にあるか + バージョン取得。"""
    path = shutil.which(name)
    if not path:
        return CheckResult(
            name=name, status="MISSING",
            detail="PATH に見つかりません",
            fix_hint=f"binary:{name}",
        )
    version = ""
    if version_args:
        rc, out = _run([path, *version_args])
        if rc == 0 and out:
            version = out.splitlines()[0]
    return CheckResult(
        name=name, status="OK",
        detail=f"{path}" + (f" — {version}" if version else ""),
    )


def check_latex_package(pkg: str) -> CheckResult:
    """kpsewhich で .sty を解決できるか確認。"""
    if not shutil.which("kpsewhich"):
        return CheckResult(
            name=pkg, status="WARN",
            detail="kpsewhich が無いため判定不能",
        )
    rc, out = _run(["kpsewhich", f"{pkg}.sty"])
    if rc == 0 and out:
        return CheckResult(name=pkg, status="OK", detail=out)
    return CheckResult(
        name=pkg, status="MISSING",
        detail=f"{pkg}.sty が見つかりません",
        fix_hint=f"sty:{pkg}",
    )


def check_pygments() -> CheckResult:
    """minted が呼ぶ pygmentize コマンド。"""
    path = shutil.which("pygmentize")
    if not path:
        return CheckResult(
            name="pygmentize", status="MISSING",
            detail="pygmentize が PATH にありません (minted がコード描画に失敗します)",
            fix_hint="pip:pygments",
        )
    rc, out = _run([path, "-V"])
    return CheckResult(
        name="pygmentize", status="OK",
        detail=out.splitlines()[0] if out else path,
    )


def check_vscode() -> CheckResult:
    path = shutil.which("code")
    if not path:
        return CheckResult(
            name="code", status="WARN",
            detail="`code` コマンドが PATH にありません (VSCode 未インストール or PATH 未設定)",
            fix_hint="vscode:install",
        )
    rc, out = _run([path, "--version"])
    if rc == 0 and out:
        first = out.splitlines()[0]
        return CheckResult(name="code", status="OK", detail=f"{path} — {first}")
    return CheckResult(name="code", status="WARN", detail=f"{path} (バージョン取得失敗)")


def check_vscode_extension(ext_id: str) -> CheckResult:
    code = shutil.which("code")
    if not code:
        return CheckResult(
            name=ext_id, status="WARN",
            detail="`code` 不在のため判定不能",
        )
    rc, out = _run([code, "--list-extensions"])
    if rc != 0:
        return CheckResult(
            name=ext_id, status="WARN",
            detail="拡張一覧の取得に失敗",
        )
    installed = {line.strip().lower() for line in out.splitlines() if line.strip()}
    if ext_id.lower() in installed:
        return CheckResult(name=ext_id, status="OK", detail="インストール済")
    return CheckResult(
        name=ext_id, status="MISSING",
        detail="未インストール",
        fix_hint=f"vscode-ext:{ext_id}",
    )


def check_python_version() -> CheckResult:
    v = sys.version_info
    detail = f"{v.major}.{v.minor}.{v.micro}"
    if v < (3, 10):
        return CheckResult(
            name="python3", status="WARN",
            detail=f"{detail} (推奨 3.10+, 一部の type hint が動かない可能性)",
            fix_hint="python:upgrade",
        )
    return CheckResult(name="python3", status="OK", detail=detail)


# --------------------------------------------------------------------------
# 集約: カテゴリ別チェック
# --------------------------------------------------------------------------


def run_all_checks() -> list[CheckCategory]:
    """全カテゴリを実行。"""
    cats: list[CheckCategory] = []

    # 必須
    required = CheckCategory(title="必須")
    required.results.append(check_command("lualatex", ["--version"]))
    required.results.append(check_command("latexmk", ["--version"]))
    required.results.append(check_python_version())
    for pkg in FOUNDATIONAL_PACKAGES:
        required.results.append(check_latex_package(pkg))
    cats.append(required)

    # 理工系
    science = CheckCategory(title="理工系プリセット (推奨)")
    for pkg in SCIENCE_PACKAGES:
        science.results.append(check_latex_package(pkg))
    cats.append(science)

    # オプション
    optional = CheckCategory(title="オプション")
    for pkg in OPTIONAL_PACKAGES:
        optional.results.append(check_latex_package(pkg))
    optional.results.append(check_pygments())
    cats.append(optional)

    # 日本語 BibTeX 系
    bibtex = CheckCategory(title="日本語 BibTeX / 索引")
    bibtex.results.append(check_command("upbibtex", ["--version"]))
    bibtex.results.append(check_command("biber", ["--version"]))
    bibtex.results.append(check_command("mendex", ["-h"]))
    cats.append(bibtex)

    # VSCode
    vscode = CheckCategory(title="VSCode")
    vscode.results.append(check_vscode())
    vscode.results.append(check_vscode_extension("james-yu.latex-workshop"))
    cats.append(vscode)

    return cats


# --------------------------------------------------------------------------
# 出力
# --------------------------------------------------------------------------


_STATUS_MARK = {"OK": "✓", "WARN": "⚠", "MISSING": "✗"}


def render_text_report(cats: list[CheckCategory], plat: Platform) -> str:
    lines: list[str] = []
    lines.append("=" * 60)
    lines.append(f" 環境チェック (latex-report-template) — platform={plat}")
    lines.append("=" * 60)
    for cat in cats:
        lines.append(f"\n[{cat.title}]")
        for r in cat.results:
            mark = _STATUS_MARK[r.status]
            lines.append(f"  {mark} {r.name:<25} {r.detail}")
    lines.append("")
    lines.append("=" * 60)
    lines.append(" サマリ")
    lines.append("=" * 60)
    total_missing = 0
    total_warn = 0
    for cat in cats:
        c = cat.status_counts()
        total_missing += c["MISSING"]
        total_warn += c["WARN"]
        flag = "✓" if c["MISSING"] == 0 and c["WARN"] == 0 else "!"
        lines.append(
            f"  {flag} {cat.title:<25} OK={c['OK']:>2} WARN={c['WARN']:>2} MISSING={c['MISSING']:>2}"
        )
    lines.append("")
    if total_missing == 0 and total_warn == 0:
        lines.append("  全項目クリア。テンプレートをそのまま使えます。")
    else:
        lines.append(f"  不足: MISSING={total_missing}, WARN={total_warn}")
        lines.append("  --fix で修復コマンドを実行できます (apt 系は sudo が必要)")
    return "\n".join(lines) + "\n"


def render_json_report(cats: list[CheckCategory], plat: Platform) -> str:
    payload = {
        "platform": plat,
        "categories": [
            {
                "title": cat.title,
                "results": [asdict(r) for r in cat.results],
                "counts": cat.status_counts(),
            }
            for cat in cats
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


# --------------------------------------------------------------------------
# 修復コマンドのプラン (--fix)
# --------------------------------------------------------------------------


@dataclass
class FixPlan:
    apt_packages: set[str] = field(default_factory=set)
    pip_packages: set[str] = field(default_factory=set)
    vscode_extensions: set[str] = field(default_factory=set)
    notes: list[str] = field(default_factory=list)


def build_fix_plan(cats: list[CheckCategory], plat: Platform) -> FixPlan:
    plan = FixPlan()
    for cat in cats:
        for r in cat.results:
            if not r.fix_hint:
                continue
            kind, _, target = r.fix_hint.partition(":")
            if kind == "sty":
                # apt でも tlmgr でも target を含む親パッケージへマップ
                if plat in ("wsl", "linux"):
                    pkg = APT_PACKAGE_MAP.get(target)
                    if pkg:
                        plan.apt_packages.add(pkg)
                    else:
                        plan.notes.append(f"未マップの .sty: {target} — texlive-full 推奨")
                elif plat == "darwin":
                    plan.notes.append(f"tlmgr install {target}")
                else:
                    plan.notes.append(f"MikTeX で {target} をインストール")
            elif kind == "binary":
                if plat in ("wsl", "linux"):
                    if target == "lualatex":
                        plan.apt_packages.add("texlive-luatex")
                    elif target == "latexmk":
                        plan.apt_packages.add("latexmk")
                    elif target == "upbibtex" or target == "mendex":
                        plan.apt_packages.add("texlive-lang-japanese")
                    elif target == "biber":
                        plan.apt_packages.add("biber")
                    else:
                        plan.notes.append(f"未マップの binary: {target}")
                elif plat == "darwin":
                    plan.notes.append(f"brew install {target} (または mactex 一式)")
            elif kind == "pip":
                plan.pip_packages.add(target)
            elif kind == "vscode-ext":
                plan.vscode_extensions.add(target)
            elif kind == "vscode:install":
                plan.notes.append(
                    "VSCode をインストールしてください: https://code.visualstudio.com/"
                )
    return plan


def render_fix_plan(plan: FixPlan, plat: Platform) -> str:
    lines = ["=" * 60, " 修復プラン", "=" * 60]
    if plan.apt_packages:
        if plat in ("wsl", "linux"):
            pkgs = " ".join(sorted(plan.apt_packages))
            lines.append(f"  $ sudo apt update && sudo apt install -y {pkgs}")
    if plan.pip_packages:
        pkgs = " ".join(sorted(plan.pip_packages))
        lines.append(f"  $ pip install --user {pkgs}")
    if plan.vscode_extensions:
        for ext in sorted(plan.vscode_extensions):
            lines.append(f"  $ code --install-extension {ext}")
    for note in plan.notes:
        lines.append(f"  • {note}")
    if not (plan.apt_packages or plan.pip_packages or plan.vscode_extensions or plan.notes):
        lines.append("  (修復項目なし)")
    return "\n".join(lines) + "\n"


def execute_fix_plan(plan: FixPlan, plat: Platform, *, assume_yes: bool) -> int:
    """修復コマンドを順次実行。失敗があっても続行 (集計のみ返す)。"""
    rc_total = 0

    def run_with_confirm(cmd: list[str]) -> int:
        print(f"  $ {' '.join(cmd)}")
        if not assume_yes:
            ans = input("    実行する? [y/N]: ").strip().lower()
            if ans not in ("y", "yes"):
                print("    skip")
                return 0
        try:
            rc = subprocess.call(cmd)
        except FileNotFoundError as e:
            print(f"    [error] {e}")
            return 127
        return rc

    if plan.apt_packages and plat in ("wsl", "linux"):
        cmd = ["sudo", "apt", "install", "-y", *sorted(plan.apt_packages)]
        rc_total |= run_with_confirm(cmd)
    if plan.pip_packages:
        cmd = [sys.executable, "-m", "pip", "install", "--user", *sorted(plan.pip_packages)]
        rc_total |= run_with_confirm(cmd)
    for ext in sorted(plan.vscode_extensions):
        cmd = ["code", "--install-extension", ext]
        rc_total |= run_with_confirm(cmd)
    for note in plan.notes:
        print(f"  [手動対応] {note}")
    return rc_total


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="LaTeX レポートテンプレート用 環境診断"
    )
    parser.add_argument("--json", action="store_true", help="JSON で結果を出力")
    parser.add_argument(
        "--strict", action="store_true",
        help="WARN も失敗扱い (exit code 1)",
    )
    parser.add_argument(
        "--fix", action="store_true",
        help="不足分のインストールを実行 (各コマンドで確認プロンプト)",
    )
    parser.add_argument(
        "--yes", "-y", action="store_true",
        help="--fix 時に確認プロンプトをスキップ",
    )
    args = parser.parse_args(argv)

    plat = detect_platform()
    cats = run_all_checks()

    if args.json:
        print(render_json_report(cats, plat))
    else:
        print(render_text_report(cats, plat))

    plan = build_fix_plan(cats, plat)
    if not args.json:
        print(render_fix_plan(plan, plat))

    if args.fix:
        if args.json:
            # JSON モードでも修復は実行可能だが対話なし
            args.yes = True
        print("\n" + "=" * 60)
        print(" 修復を実行します")
        print("=" * 60)
        execute_fix_plan(plan, plat, assume_yes=args.yes)
        print("\n修復後に再度 `python3 check_env.py` を実行して確認してください。")

    # exit code
    total_missing = sum(c.status_counts()["MISSING"] for c in cats)
    total_warn = sum(c.status_counts()["WARN"] for c in cats)
    if total_missing > 0:
        return 1
    if args.strict and total_warn > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# verified: unbuffered
