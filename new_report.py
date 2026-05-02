"""Interactive (and notebook-callable) generator for new LaTeX report folders.

Supports four report types (実験 / 課題 / エッセイ / 自由) and three build profiles
(軽量 / 中量 / 完全). All metadata fields are optional — empty input excludes
the field from the output entirely.

Usage from CLI::

    python3 new_report.py
    python3 new_report.py --force
    python3 new_report.py --no-cache

Usage from a Jupyter notebook::

    from new_report import (
        ReportType, ReportMeta, ReportLayout, ReportFeatures,
        BuildProfile, ReportConfig, generate_report,
        render_main_tex, render_titlepage_tex,
    )
    cfg = ReportConfig(
        report_type=ReportType.LAB,
        meta=ReportMeta(
            folder_name="R1",
            title="ホール効果",
            author_name="山田 太郎",
            activity_date="2026-05-15",
            advisor="山田 太郎",
        ),
        profile=BuildProfile.MEDIUM,
    )
    generate_report(cfg, dest_root="reports")
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.stdout.reconfigure(line_buffering=True)

from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Literal, Optional


# --------------------------------------------------------------------------
# Type, profile, and label models
# --------------------------------------------------------------------------


class ReportType(str, Enum):
    """レポート種別。titlepage のラベル文言とデフォルト動作を決める。"""

    LAB = "lab"               # 実験レポ
    ASSIGNMENT = "assignment" # 課題レポ
    ESSAY = "essay"           # 論文・エッセイ
    FREE = "free"             # 自由

    @property
    def display_name(self) -> str:
        return {
            ReportType.LAB: "実験レポ",
            ReportType.ASSIGNMENT: "課題レポ",
            ReportType.ESSAY: "論文・エッセイ",
            ReportType.FREE: "自由",
        }[self]


class BuildProfile(str, Enum):
    LIGHT = "light"
    MEDIUM = "medium"
    FULL = "full"

    @property
    def recipe_name(self) -> str:
        return {
            BuildProfile.LIGHT: "🚀 軽量 (lualatex × 1)",
            BuildProfile.MEDIUM: "🖼 中量 (lualatex × 2)",
            BuildProfile.FULL: "📚 完全 (latexmk + bibtex)",
        }[self]


@dataclass
class ReportLabels:
    """titlepage の表で使う各項目のラベル文字列。"""

    title: str = "タイトル"
    activity_date: str = "日付"
    submission_date: str = "提出日"
    advisor: str = "担当者"
    group_number: str = "グループ"
    coauthors: str = "共著者"
    author_name: str = "氏名"
    author_id: str = "学籍番号"


REPORT_TYPE_LABELS: dict[ReportType, ReportLabels] = {
    ReportType.LAB: ReportLabels(
        title="実験題目",
        activity_date="実験実施年月日",
        submission_date="レポート提出日",
        advisor="指導教員",
        group_number="班番号",
        coauthors="共同実験者",
    ),
    ReportType.ASSIGNMENT: ReportLabels(
        title="課題名",
        activity_date="課題実施日",
        submission_date="提出日",
        advisor="担当教員",
        group_number="グループ",
        coauthors="共同提出者",
    ),
    ReportType.ESSAY: ReportLabels(
        title="題目",
        activity_date="執筆日",
        submission_date="提出日",
        advisor="指導教官",
        group_number="所属",
        coauthors="共著者",
    ),
    ReportType.FREE: ReportLabels(),
}


# --------------------------------------------------------------------------
# Data models
# --------------------------------------------------------------------------


@dataclass
class ReportMeta:
    """レポート個別のメタデータ。folder_name 以外はすべて省略可 (None = 出力に含めない)。"""

    folder_name: str
    title: Optional[str] = None
    author_name: Optional[str] = None
    author_id: Optional[str] = None
    activity_date: Optional[str] = None
    advisor: Optional[str] = None
    group_number: Optional[str] = None
    coauthors: list[tuple[str, str]] = field(default_factory=list)
    report_series: Optional[str] = None  # コース全体のシリーズ名 (例: 電気・電子工学実験報告書)
    header_right: Optional[str] = None
    labels_override: Optional[ReportLabels] = None  # ラベル個別カスタマイズ


@dataclass
class ReportLayout:
    paper_size: str = "a4paper"
    font_size: str = "11pt"
    margin_top: int = 30
    margin_bottom: int = 30
    margin_left: int = 25
    margin_right: int = 25
    baselinestretch: float = 1.5
    main_font: str = "Times New Roman"
    columns: int = 1
    link_color: str = "blue"
    cite_color: str = "red"
    url_color: str = "green"


BodyTemplate = Literal["experiment", "assignment", "freeform"]
BibStyle = Literal["junsrt", "plain", "unsrt", "abbrv", "ieeetr"]
PackagePreset = Literal["humanities", "science", "programming", "full", "custom"]


@dataclass
class PackageOptions:
    """foundational パッケージ (geometry/luatexja/fontspec/fancyhdr/hyperref/xcolor/array)
    は常に有効。下記はすべて opt-in/out 可能。"""

    math_basic: bool = True       # amsmath / amssymb / amsfonts / mathtools
    siunitx: bool = True          # 単位記号 (重い)
    figures: bool = True          # graphicx / float
    multicol: bool = True
    algorithm2e: bool = True      # 疑似コード
    minted: bool = False          # コードハイライト (要 --shell-escape + Pygments)
    listings: bool = False        # minted の軽量代替
    pdfpages: bool = False        # PDF 全体の挿入
    mdframed: bool = False        # 枠囲み
    media9: bool = False          # 動画埋込 (Adobe Reader でのみ動作)


PACKAGE_PRESETS: dict[PackagePreset, PackageOptions] = {
    "humanities": PackageOptions(
        math_basic=False, siunitx=False, figures=False,
        multicol=False, algorithm2e=False,
    ),
    "science": PackageOptions(),  # 全デフォルト
    "programming": PackageOptions(
        math_basic=True, siunitx=False, figures=True,
        multicol=False, algorithm2e=True, minted=True,
    ),
    "full": PackageOptions(
        math_basic=True, siunitx=True, figures=True, multicol=True,
        algorithm2e=True, minted=True, pdfpages=True, mdframed=True,
    ),
}


@dataclass
class ReportFeatures:
    titlepage: bool = True
    titlepage_grade_box: bool = True
    submission_date_row: bool = True
    table_of_contents: bool = True
    toc_depth: int = 2
    abstract: bool = False
    body_template: BodyTemplate = "experiment"
    bibliography: bool = False
    bib_style: BibStyle = "junsrt"
    packages: PackageOptions = field(default_factory=PackageOptions)
    main_filename: str = "main.tex"


@dataclass
class ReportConfig:
    meta: ReportMeta
    report_type: ReportType = ReportType.LAB
    layout: ReportLayout = field(default_factory=ReportLayout)
    features: ReportFeatures = field(default_factory=ReportFeatures)
    profile: BuildProfile = BuildProfile.LIGHT

    @property
    def labels(self) -> ReportLabels:
        return self.meta.labels_override or REPORT_TYPE_LABELS[self.report_type]


# --------------------------------------------------------------------------
# Profile / type → which fields to ask, which body template, which features
# --------------------------------------------------------------------------


# 各プロファイルでデフォルト ON となるメタフィールド集合
PROFILE_META_FIELDS: dict[BuildProfile, list[str]] = {
    BuildProfile.LIGHT: ["title", "author_name"],
    BuildProfile.MEDIUM: [
        "title", "author_name", "author_id", "activity_date",
        "advisor", "header_right",
    ],
    BuildProfile.FULL: [
        "title", "author_name", "author_id", "activity_date",
        "advisor", "group_number", "coauthors",
        "header_right", "report_series",
    ],
}

# 各種別で抑制されるフィールド (元来関係ないもの)
TYPE_SUPPRESSED_FIELDS: dict[ReportType, set[str]] = {
    ReportType.LAB: set(),
    ReportType.ASSIGNMENT: {"group_number"},
    ReportType.ESSAY: {"group_number", "coauthors"},
    ReportType.FREE: set(),
}

ALL_OPTIONAL_META_FIELDS = [
    "title", "author_name", "author_id", "activity_date",
    "advisor", "group_number", "coauthors",
    "header_right", "report_series",
]


def default_package_preset_for(report_type: ReportType) -> PackagePreset:
    """種別から妥当なパッケージプリセットを返す。"""
    if report_type == ReportType.ESSAY:
        return "humanities"
    return "science"


def default_features_for(report_type: ReportType, profile: BuildProfile) -> ReportFeatures:
    """種別とプロファイルから ReportFeatures の妥当なデフォルトを作る。"""
    body_template: BodyTemplate
    if report_type == ReportType.LAB:
        body_template = "experiment"
    elif report_type == ReportType.ASSIGNMENT:
        body_template = "assignment"
    else:
        body_template = "freeform"

    packages = PACKAGE_PRESETS[default_package_preset_for(report_type)]

    if profile == BuildProfile.LIGHT:
        return ReportFeatures(
            titlepage=False, titlepage_grade_box=False,
            submission_date_row=False,
            table_of_contents=False, abstract=False,
            body_template=body_template, bibliography=False,
            packages=packages,
        )
    if profile == BuildProfile.MEDIUM:
        return ReportFeatures(
            titlepage=True,
            titlepage_grade_box=(report_type == ReportType.LAB),
            submission_date_row=True,
            table_of_contents=True, abstract=False,
            body_template=body_template, bibliography=False,
            packages=packages,
        )
    # FULL
    return ReportFeatures(
        titlepage=True,
        titlepage_grade_box=(report_type == ReportType.LAB),
        submission_date_row=True,
        table_of_contents=True, abstract=False,
        body_template=body_template, bibliography=True,
        packages=packages,
    )


# --------------------------------------------------------------------------
# Validation helpers
# --------------------------------------------------------------------------


_FOLDER_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")
_PAPER_SIZES = ("a3paper", "a4paper", "b5paper", "letterpaper")
_FONT_SIZES = ("9pt", "10pt", "11pt", "12pt")
_BIB_STYLES: tuple[BibStyle, ...] = ("junsrt", "plain", "unsrt", "abbrv", "ieeetr")
_BODY_TEMPLATES: tuple[BodyTemplate, ...] = ("experiment", "assignment", "freeform")


def validate_folder_name(name: str) -> None:
    if not name:
        raise ValueError("フォルダ名が空です")
    if not _FOLDER_NAME_RE.match(name):
        raise ValueError(f"フォルダ名 {name!r} は半角英数字・ハイフン・アンダースコアのみ可")


def validate_main_filename(name: str) -> None:
    if not name.endswith(".tex"):
        raise ValueError("メインファイル名は .tex で終わる必要があります")
    if "/" in name or "\\" in name:
        raise ValueError("メインファイル名にパス区切り文字は使えません")


# --------------------------------------------------------------------------
# Pure render functions
# --------------------------------------------------------------------------


def _emit_command(name: str, value: Optional[str]) -> str:
    """\\newcommand を出す。None なら空文字 (マクロ自体は定義し downstream エラーを避ける)。"""
    safe = value if value is not None else ""
    return f"\\newcommand{{\\{name}}}{{{safe}}}"


def render_variables_tex(meta: ReportMeta, layout: ReportLayout) -> str:
    """変数定義。すべてのマクロを定義 (None 値は空文字)。"""
    lines = [
        "% --- レポート固有設定 (new_report.py 生成) ---",
        "% None 項目は空マクロとして定義されます (titlepage 側で空行は省略)。",
        "",
        _emit_command("reporttitle", meta.title),
        _emit_command("authorname", meta.author_name),
        _emit_command("authorid", meta.author_id),
        _emit_command("reportdate", meta.activity_date),
        _emit_command("advisor", meta.advisor),
        _emit_command("groupnumber", meta.group_number),
        _emit_command("reportseries", meta.report_series),
        _emit_command("headerright", meta.header_right),
        "",
        "% 共著者一覧 (titlepage で展開)",
        f"\\newcommand{{\\coauthors}}{{{_render_coauthor_rows(meta.coauthors)}}}",
        "",
        "% 余白 (mm)",
        f"\\newcommand{{\\margintop}}{{{layout.margin_top}}}",
        f"\\newcommand{{\\marginbottom}}{{{layout.margin_bottom}}}",
        f"\\newcommand{{\\marginleft}}{{{layout.margin_left}}}",
        f"\\newcommand{{\\marginright}}{{{layout.margin_right}}}",
        "",
        "% フッター中央 (デフォルト: ページ番号)",
        "\\newcommand{\\footercenter}{\\thepage}",
    ]
    return "\n".join(lines) + "\n"


def _render_coauthor_rows(coauthors: Iterable[tuple[str, str]]) -> str:
    rows = list(coauthors)
    if not rows:
        return ""
    return " \\\\ ".join(f"{sid} {name}" for sid, name in rows)


def render_main_tex(config: ReportConfig) -> str:
    meta = config.meta
    layout = config.layout
    features = config.features
    labels = config.labels

    class_opts = [layout.font_size, layout.paper_size]
    if layout.columns == 2:
        class_opts.append("twocolumn")

    parts: list[str] = []
    parts.append(f"\\documentclass[{','.join(class_opts)}]{{extarticle}}")
    parts.append("\\input{settingfiles/variables.tex}")
    parts.append("\\input{settingfiles/preamble.tex}")
    parts.append("")
    parts.append("\\begin{document}")
    parts.append("")

    if features.titlepage:
        parts.append("\\input{settingfiles/titlepage.tex}")
        parts.append("\\thispagestyle{plain}")
        parts.append("")

    if features.abstract:
        parts.append("\\begin{abstract}")
        parts.append("ここに概要を書きます。")
        parts.append("\\end{abstract}")
        parts.append("")

    if features.table_of_contents:
        parts.append("\\clearpage")
        parts.append("\\tableofcontents")
        parts.append("\\clearpage")
        parts.append("")

    parts.extend(_render_body_skeleton(features.body_template, meta.title or labels.title))

    parts.append("\\clearpage")
    if features.bibliography:
        parts.append("% \\nocite{*} は bib 全エントリを暗黙引用 (cite なしでも bibtex がエラーを出さない)。")
        parts.append("% 実引用を書き始めたら削除して構いません。")
        parts.append("\\nocite{*}")
        parts.append(f"\\bibliographystyle{{{features.bib_style}}}")
        parts.append("\\bibliography{bib/references}")
    else:
        parts.append("% --- 参考文献は無効 (bib/references.bib に追記後、コメント解除) ---")
        parts.append(f"% \\bibliographystyle{{{features.bib_style}}}")
        parts.append("% \\bibliography{bib/references}")
    parts.append("\\end{document}")
    return "\n".join(parts) + "\n"


def _render_body_skeleton(template: BodyTemplate, title_hint: str) -> list[str]:
    if template == "experiment":
        return [
            "\\section{目的と解説}",
            f"% {title_hint} のレポートをここから書き始めます",
            "",
            "\\section{実験方法}", "",
            "\\section{実験結果}", "",
            "\\clearpage",
            "\\section{考察}", "",
            "\\clearpage",
            "\\section{結論}", "",
        ]
    if template == "assignment":
        return [
            "\\section{問題1}", "",
            "\\section{問題2}", "",
            "\\section{問題3}", "",
        ]
    return [
        "\\section*{本文}",
        f"% {title_hint} の本文をここから書きます。",
        "",
    ]


def render_preamble_tex(config: ReportConfig) -> str:
    layout = config.layout
    features = config.features

    lines: list[str] = []
    lines.append("% プリアンブル (new_report.py 生成・正準版)")
    lines.append("")
    lines.append("\\usepackage[margin=2.5cm]{geometry}")
    lines.append("\\usepackage{luatexja}")
    lines.append("\\usepackage{luatexja-fontspec}")
    lines.append("\\usepackage{fontspec}")
    lines.append(f"\\setmainfont{{{layout.main_font}}}")
    lines.append("")
    lines.append("\\geometry{")
    lines.append("  top=\\margintop mm,")
    lines.append("  bottom=\\marginbottom mm,")
    lines.append("  left=\\marginleft mm,")
    lines.append("  right=\\marginright mm")
    lines.append("}")
    lines.append("")
    lines.append("\\usepackage{fancyhdr}")
    lines.append("\\pagestyle{fancy}")
    lines.append("\\lhead{\\leftmark}")
    lines.append("\\rhead{\\textbf{\\headerright}}")
    lines.append("\\cfoot{\\footercenter}")
    lines.append("\\fancypagestyle{plain}{\\fancyhf{}}")
    lines.append("")
    if features.table_of_contents:
        lines.append("\\usepackage{tocloft}")
        lines.append(f"\\setcounter{{tocdepth}}{{{features.toc_depth}}}")
        lines.append("\\renewcommand{\\contentsname}{目次}")
        lines.append("")
    if features.abstract:
        lines.append("\\renewcommand{\\abstractname}{概要}")
        lines.append("")
    lines.append(
        f"\\usepackage[colorlinks=true, linkcolor={layout.link_color}, "
        f"citecolor={layout.cite_color}, urlcolor={layout.url_color}]{{hyperref}}"
    )
    lines.append("")
    if features.bibliography:
        lines.append("\\usepackage[numbers,sort&compress]{natbib}")
        lines.append("")
    pkg = features.packages

    lines.append("% --- 表 (常時) ---")
    lines.append("\\usepackage{array}")
    lines.append("")
    if pkg.figures:
        lines.append("% --- 図 ---")
        lines.append("\\usepackage{graphicx}")
        lines.append("\\usepackage{float}")
        lines.append("")
    if pkg.math_basic:
        lines.append("% --- 数式 (基本) ---")
        lines.append("\\usepackage{amsmath}")
        lines.append("\\usepackage{amssymb}")
        lines.append("\\usepackage{amsfonts}")
        lines.append("\\usepackage{mathtools}")
        lines.append("")
    if pkg.siunitx:
        lines.append("% --- 単位 ---")
        lines.append("\\usepackage{siunitx}")
        lines.append("")
    lines.append("% --- 色 (常時) ---")
    lines.append("\\usepackage[x11names]{xcolor}")
    lines.append("\\definecolor{important}{rgb}{0.8,0.2,0.2}")
    lines.append("")
    if pkg.multicol:
        lines.append("\\usepackage{multicol}")
        lines.append("")
    if pkg.algorithm2e:
        lines.append("% --- アルゴリズム疑似コード ---")
        lines.append("\\usepackage{algorithm2e}")
        lines.append("")
    if pkg.minted or pkg.listings or pkg.pdfpages or pkg.mdframed or pkg.media9:
        lines.append("% --- オプションパッケージ ---")
        if pkg.minted:
            lines.append("\\usepackage{minted}  % 要 --shell-escape + Python pygments")
        if pkg.listings:
            lines.append("\\usepackage{listings}  % コードハイライト軽量版")
        if pkg.pdfpages:
            lines.append("\\usepackage{pdfpages}  % PDF全体の挿入")
        if pkg.mdframed:
            lines.append("\\usepackage{mdframed}  % 枠囲み")
        if pkg.media9:
            lines.append("\\usepackage{media9}  % 動画埋込")
        lines.append("")
    lines.append(f"\\renewcommand{{\\baselinestretch}}{{{layout.baselinestretch}}}")
    lines.append("\\renewcommand{\\figurename}{図}")
    lines.append("\\renewcommand{\\tablename}{表}")
    lines.append("\\renewcommand{\\refname}{参考文献}")
    lines.append(r"\renewcommand{\today}{\number\year 年\number\month 月\number\day 日}")
    return "\n".join(lines) + "\n"


def render_titlepage_tex(config: ReportConfig) -> str:
    """titlepage は値が入っている行だけ表に並べる。"""
    meta = config.meta
    features = config.features
    labels = config.labels

    parts: list[str] = []
    parts.append("% タイトルページ (new_report.py 生成)")
    parts.append("\\thispagestyle{empty}")
    parts.append("")

    if features.titlepage_grade_box:
        parts.append("\\begin{center}")
        parts.append("  \\renewcommand{\\arraystretch}{2}")
        parts.append("  \\begin{tabular}{|p{0.3\\linewidth}|p{0.5\\linewidth}|}")
        parts.append("    \\hline")
        parts.append("    受付   & \\\\ \\hline")
        parts.append("    受付日 & \\\\ \\hline")
        parts.append("    評点   & \\\\ \\hline")
        parts.append("  \\end{tabular}")
        parts.append("\\end{center}")
        parts.append("")
        parts.append("\\vspace{40em}")
        parts.append("")
    else:
        parts.append("\\vspace*{4em}")
        parts.append("")

    parts.append("\\begin{center}")
    if meta.report_series is not None:
        parts.append("  {\\Huge \\textbf{\\reportseries}} \\\\")
        parts.append("  \\vspace{6em}")
    elif meta.title is not None:
        parts.append("  {\\Huge \\textbf{\\reporttitle}} \\\\")
        parts.append("  \\vspace{6em}")

    rows = _build_titlepage_rows(meta, features, labels)
    if rows:
        parts.append("  \\renewcommand{\\arraystretch}{2}")
        parts.append("  \\begin{tabular}{|p{0.3\\linewidth}|p{0.5\\linewidth}|}")
        parts.append("    \\hline")
        for label, body in rows:
            parts.append(f"    {label} & {body} \\\\ \\hline")
        parts.append("  \\end{tabular}")
    parts.append("\\end{center}")
    return "\n".join(parts) + "\n"


def _build_titlepage_rows(
    meta: ReportMeta, features: ReportFeatures, labels: ReportLabels
) -> list[tuple[str, str]]:
    """titlepage 表の (label, body) 行リストを構築。値が無いものは出さない。"""
    rows: list[tuple[str, str]] = []
    if meta.title is not None and meta.report_series is not None:
        # シリーズ名が大タイトル、個別タイトルは表内に出す
        rows.append((labels.title, "\\reporttitle"))
    elif meta.title is not None and meta.report_series is None:
        # 個別タイトルが大タイトルとして既に出ているので、表での重複は避ける
        pass
    if meta.activity_date is not None:
        rows.append((labels.activity_date, "\\reportdate"))
    if features.submission_date_row:
        rows.append((labels.submission_date, "\\today"))
    if meta.advisor is not None:
        rows.append((labels.advisor, "\\advisor"))
    if meta.group_number is not None:
        rows.append((labels.group_number, "\\groupnumber"))
    if meta.author_name is not None or meta.author_id is not None:
        if meta.author_id is not None and meta.author_name is not None:
            rows.append((f"報告者 {labels.author_id}・{labels.author_name}", "\\authorid\\ \\authorname"))
        elif meta.author_id is not None:
            rows.append((labels.author_id, "\\authorid"))
        else:
            rows.append((labels.author_name, "\\authorname"))
    if meta.coauthors:
        rows.append((labels.coauthors, "\\coauthors"))
    return rows


def render_latexmkrc(features: ReportFeatures) -> str:
    return r"""# latexmkrc (new_report.py 生成)
$pdf_mode = 1;
$latex    = 'lualatex -synctex=1 -interaction=nonstopmode -halt-on-error -file-line-error %O %S';
$pdflatex = 'lualatex -synctex=1 -interaction=nonstopmode -halt-on-error -file-line-error %O %S';

# BibTeX (日本語文献対応)
$bibtex     = 'upbibtex %O %B';
$biber      = 'biber --bblencoding=utf8 -u -U --output_safechars %O %B';
$bibtex_use = 1;
$makeindex  = 'mendex -U -r -c -s jind.ist %O -o %D %S';

$max_repeat  = 3;
$force_mode  = 0;
$go_mode     = 1;
$recorder    = 1;

$clean_ext = 'aux bbl blg idx ind lof lot out toc acn acr alg glg glo gls fls log fdb_latexmk dvi';
$cleanup_mode = 0;

$hash_calc_ignore_pattern{'pdf'} = '^';
$hash_calc_ignore_pattern{'ps'}  = '^';

@default_files = ('MAIN_TEX_NAME');

$preview_continuous_mode = 0;
$pdf_update_method       = 0;
if ($^O eq 'linux') {
    $pdf_previewer = 'xdg-open %S';
} elsif ($^O eq 'darwin') {
    $pdf_previewer = 'open %S';
} else {
    $pdf_previewer = 'cmd /c start "" "%S"';
}
""".replace("MAIN_TEX_NAME", features.main_filename)


def render_vscode_settings(profile: BuildProfile, features: ReportFeatures) -> str:
    extra_args = ["-shell-escape"] if features.packages.minted else []
    settings: dict[str, Any] = {
        "files.exclude": {
            "**/*.aux": True, "**/*.bbl": True, "**/*.blg": True,
            "**/*.fdb_latexmk": True, "**/*.fls": True, "**/*.log": True,
            "**/*.out": True, "**/*.toc": True, "**/*.synctex.gz": True,
            "**/*.bcf": True, "**/*.run.xml": True,
        },
        "latex-workshop.latex.tools": [
            {
                "name": "lualatex-1",
                "command": "lualatex",
                "args": [
                    *extra_args,
                    "-synctex=1", "-interaction=nonstopmode",
                    "-halt-on-error", "-file-line-error", "%DOC%",
                ],
            },
            {
                "name": "latexmk-full",
                "command": "latexmk",
                "args": [
                    *extra_args,
                    "-r", ".latexmkrc",
                    "-synctex=1", "-interaction=nonstopmode",
                    "-halt-on-error", "-file-line-error",
                    "-lualatex", "%DOC%",
                ],
            },
        ],
        "latex-workshop.latex.recipes": [
            {"name": BuildProfile.LIGHT.recipe_name, "tools": ["lualatex-1"]},
            {"name": BuildProfile.MEDIUM.recipe_name, "tools": ["lualatex-1", "lualatex-1"]},
            {"name": BuildProfile.FULL.recipe_name, "tools": ["latexmk-full"]},
        ],
        "latex-workshop.latex.recipe.default": profile.recipe_name,
        "latex-workshop.latex.autoBuild.run": "onSave",
        "latex-workshop.view.pdf.viewer": "tab",
        "latex-workshop.synctex.synctexjs.enabled": True,
        "latex-workshop.latex.clean.enabled": True,
        "latex-workshop.latex.clean.fileTypes": [
            "*.aux", "*.fdb_latexmk", "*.fls", "*.log", "*.out", "*.toc",
            "*.synctex.gz", "*.bbl", "*.blg",
        ],
        "latex-workshop.latex.autoClean.run": "onBuilt",
        "[latex]": {
            "editor.formatOnSave": False,
            "editor.defaultFormatter": "James-Yu.latex-workshop",
        },
    }
    return json.dumps(settings, ensure_ascii=False, indent=2) + "\n"


def render_gitignore() -> str:
    return (
        "# LaTeX build artifacts\n"
        "*.aux\n*.bbl\n*.blg\n*.fdb_latexmk\n*.fls\n*.log\n*.out\n*.toc\n"
        "*.synctex.gz\n*.bcf\n*.run.xml\n*.idx\n*.ind\n*.lof\n*.lot\n"
        "_minted*/\n"
    )


def render_empty_bib(*, with_placeholder: bool = False) -> str:
    intro = (
        "% 参考文献データベース\n"
        "% フォーマット (アットマーク 記号を行頭につける):\n"
        "%   article{key, author = {著者名}, title = {タイトル},\n"
        "%           journal = {誌名}, year = {2026}}\n"
        "% 詳細は README または BibTeX 公式ドキュメント参照。\n"
    )
    if with_placeholder:
        return (
            intro
            + "%\n"
            + "% 下記は初回ビルドで bibtex を成功させるための仮エントリ。\n"
            + "% 実エントリを追加したら削除して構いません。\n"
            + "@misc{placeholder_remove_me,\n"
            + "  title  = {(削除可) 初期テンプレートの仮エントリ},\n"
            + "  author = {new\\_report.py},\n"
            + "  year   = {2026}\n"
            + "}\n"
        )
    return intro


# --------------------------------------------------------------------------
# Filesystem orchestrator
# --------------------------------------------------------------------------


@dataclass
class GenerateResult:
    path: Path
    files_written: list[Path]


def generate_report(
    config: ReportConfig,
    dest_root: str | Path = "reports",
    *,
    force: bool = False,
) -> GenerateResult:
    validate_folder_name(config.meta.folder_name)
    validate_main_filename(config.features.main_filename)

    dest_root = Path(dest_root)
    target = dest_root / config.meta.folder_name
    if target.exists() and not force:
        raise FileExistsError(f"{target} は既に存在します。--force で上書きできます")

    files: dict[Path, str] = {
        target / config.features.main_filename: render_main_tex(config),
        target / "settingfiles" / "variables.tex": render_variables_tex(config.meta, config.layout),
        target / "settingfiles" / "preamble.tex": render_preamble_tex(config),
        target / ".latexmkrc": render_latexmkrc(config.features),
        target / ".vscode" / "settings.json": render_vscode_settings(config.profile, config.features),
        target / ".gitignore": render_gitignore(),
        target / "bib" / "references.bib": render_empty_bib(with_placeholder=config.features.bibliography),
        target / "data" / ".gitkeep": "",
    }
    if config.features.titlepage:
        files[target / "settingfiles" / "titlepage.tex"] = render_titlepage_tex(config)

    written: list[Path] = []
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        written.append(path)
    return GenerateResult(path=target, files_written=written)


# --------------------------------------------------------------------------
# Interactive CLI
# --------------------------------------------------------------------------


_SCRIPT_DIR = Path(__file__).resolve().parent
_CONFIG_DIR = _SCRIPT_DIR / ".latex-report"
# stem (拡張子なしの基準パス) で持つ。実ファイルは .yaml/.yml/.json のいずれか。
_CACHE_STEM = _CONFIG_DIR / "last_inputs"
_USER_PROFILE_STEM = _CONFIG_DIR / "user_profile"
_PRESETS_DIR = _CONFIG_DIR / "presets"

# pyyaml 任意依存。あれば YAML を使い、なければ JSON にフォールバック。
try:
    import yaml as _yaml  # type: ignore[import-untyped]
    _HAS_YAML = True
except ImportError:
    _yaml = None  # type: ignore[assignment]
    _HAS_YAML = False

_CONFIG_EXTS = (".yaml", ".yml", ".json")


def _dumps(payload: dict[str, Any]) -> tuple[str, str]:
    """payload をシリアライズ。返り値: (text, ext)。"""
    if _HAS_YAML:
        text = _yaml.safe_dump(  # type: ignore[union-attr]
            payload, allow_unicode=True, sort_keys=False,
            default_flow_style=False, indent=2,
        )
        return text, ".yaml"
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n", ".json"


def _loads(text: str, ext: str) -> dict[str, Any]:
    if ext in (".yaml", ".yml"):
        if not _HAS_YAML:
            raise RuntimeError(
                "YAML ファイルの読込には pyyaml が必要です (uv pip install pyyaml)"
            )
        return _yaml.safe_load(text) or {}  # type: ignore[union-attr]
    return json.loads(text)


def _read_config_file(stem: Path) -> tuple[dict[str, Any], Optional[Path]]:
    """stem.yaml / stem.yml / stem.json のうち存在するものを読む。

    返り値: (data, 実際の path)。どれも無ければ ({}, None)。
    """
    for ext in _CONFIG_EXTS:
        p = stem.with_suffix(ext)
        if p.exists():
            try:
                return _loads(p.read_text(encoding="utf-8"), ext), p
            except (json.JSONDecodeError, RuntimeError) as e:
                # YAML パースエラーや pyyaml 不在は黙って空扱い (壊れた設定は読み捨て)
                print(f"[warn] {p} の読込に失敗: {e}", file=sys.stderr)
                return {}, p
    return {}, None


def _write_config_file(stem: Path, payload: dict[str, Any]) -> Path:
    """payload を yaml or json で書き出す。他形式の同名ファイルは整理 (削除)。"""
    stem.parent.mkdir(parents=True, exist_ok=True)
    text, ext = _dumps(payload)
    target = stem.with_suffix(ext)
    target.write_text(text, encoding="utf-8")
    # 他形式の旧ファイルを削除して 1 stem につき 1 ファイルに正規化
    for other_ext in _CONFIG_EXTS:
        other = stem.with_suffix(other_ext)
        if other != target and other.exists():
            try:
                other.unlink()
            except OSError:
                pass
    return target

# 旧バージョン (~/.config/latex-report-template/) からの自動移行
_LEGACY_CONFIG_DIR = Path.home() / ".config" / "latex-report-template"


def _migrate_legacy_config_if_needed() -> None:
    """旧設定ディレクトリが残っていて新設定が空ならコピーで移行する (初回のみ)。"""
    if _CONFIG_DIR.exists():
        return
    if not _LEGACY_CONFIG_DIR.exists():
        return
    import shutil
    try:
        shutil.copytree(_LEGACY_CONFIG_DIR, _CONFIG_DIR)
    except Exception as e:
        print(
            f"[migrate] 移行失敗: {e}\n"
            f"  旧: {_LEGACY_CONFIG_DIR}\n"
            f"  新: {_CONFIG_DIR}",
            file=sys.stderr,
        )
        return
    print(
        f"[migrate] 旧設定を新ディレクトリにコピーしました\n"
        f"  旧: {_LEGACY_CONFIG_DIR}  (削除されません — 不要なら手動で rm)\n"
        f"  新: {_CONFIG_DIR}",
        file=sys.stderr,
    )


# モジュール読込時に一度だけ実行
_migrate_legacy_config_if_needed()


# 「滅多に変わらない」フィールド: user_profile.json に永続化される。
# 新規入力時のデフォルトとして last_inputs より下位レイヤで適用される。
_USER_PROFILE_FIELDS = ("author_name", "author_id", "group_number", "advisor")

# プリセット読込時のデフォルト再入力フィールド (毎レポートで変わるもの)。
DEFAULT_RE_PROMPT_FIELDS = ("folder_name", "title", "activity_date", "header_right")

# 再入力フィールド候補 (preset 保存時に選択可能なもの)。
ALL_RE_PROMPT_CANDIDATES = (
    "folder_name", "title", "author_name", "author_id",
    "activity_date", "advisor", "group_number",
    "header_right", "report_series", "coauthors",
)


def _load_cache() -> dict[str, Any]:
    data, _ = _read_config_file(_CACHE_STEM)
    return data


def _save_cache(config: ReportConfig) -> None:
    payload = {
        "report_type": config.report_type.value,
        "meta": asdict(config.meta),
        "layout": asdict(config.layout),
        "features": asdict(config.features),
        "profile": config.profile.value,
    }
    _write_config_file(_CACHE_STEM, payload)


def _load_user_profile() -> dict[str, Any]:
    """滅多に変わらないユーザー固有値 (氏名/学籍番号など) を取得。"""
    data, _ = _read_config_file(_USER_PROFILE_STEM)
    return data


def _save_user_profile(meta: ReportMeta) -> None:
    """ReportMeta から user identity フィールドだけ抽出して保存。

    None や空文字は保存しない (空入力で識別情報を消さないため)。
    """
    existing = _load_user_profile()
    for f in _USER_PROFILE_FIELDS:
        v = getattr(meta, f, None)
        if v:
            existing[f] = v
    _write_config_file(_USER_PROFILE_STEM, existing)


# --- プリセット ---


def _preset_stem(name: str) -> Path:
    """プリセットファイルの拡張子なしパス (実ファイルは yaml/yml/json のどれか)。"""
    safe = name.replace("/", "_").replace("\\", "_").strip()
    return _PRESETS_DIR / safe


def list_presets() -> list[str]:
    """保存済みプリセット名 (ソート済み、重複除去) を返す。"""
    if not _PRESETS_DIR.exists():
        return []
    seen: set[str] = set()
    for ext in _CONFIG_EXTS:
        for p in _PRESETS_DIR.glob(f"*{ext}"):
            seen.add(p.stem)
    return sorted(seen)


def save_preset(
    name: str, config: ReportConfig, re_prompt_fields: list[str] | None = None
) -> Path:
    """ReportConfig をプリセットとして保存。"""
    if re_prompt_fields is None:
        re_prompt_fields = list(DEFAULT_RE_PROMPT_FIELDS)
    import datetime as _dt
    payload = {
        "schema_version": "1",
        "saved_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "name": name,
        "re_prompt_fields": re_prompt_fields,
        "report_type": config.report_type.value,
        "profile": config.profile.value,
        "meta": asdict(config.meta),
        "layout": asdict(config.layout),
        "features": asdict(config.features),
    }
    return _write_config_file(_preset_stem(name), payload)


def load_preset(name: str) -> tuple[ReportConfig, list[str]]:
    """プリセットを ReportConfig + re_prompt_fields として読込。"""
    data, path = _read_config_file(_preset_stem(name))
    if path is None:
        raise FileNotFoundError(
            f"プリセット '{name}' が見つかりません: {_preset_stem(name)}.{{yaml,yml,json}}"
        )

    meta_data = dict(data["meta"])
    meta_data["coauthors"] = [tuple(c) for c in meta_data.get("coauthors", [])]
    meta_data.pop("labels_override", None)
    meta = ReportMeta(**meta_data)

    layout = ReportLayout(**data["layout"])

    features_data = dict(data["features"])
    pkg_data = features_data.pop("packages")
    packages = PackageOptions(**pkg_data)
    features = ReportFeatures(packages=packages, **features_data)

    config = ReportConfig(
        meta=meta,
        report_type=ReportType(data["report_type"]),
        layout=layout,
        features=features,
        profile=BuildProfile(data["profile"]),
    )
    re_prompt_fields = data.get("re_prompt_fields", list(DEFAULT_RE_PROMPT_FIELDS))
    return config, re_prompt_fields


def preset_summary(name: str) -> str:
    """プリセットの 1 行要約 (リスト表示用)。"""
    try:
        cfg, _ = load_preset(name)
    except Exception as e:
        return f"(読込失敗: {e})"
    parts = [
        cfg.report_type.display_name,
        cfg.profile.recipe_name.split()[0],  # "🚀" or "🖼" or "📚"
    ]
    if cfg.meta.group_number:
        parts.append(cfg.meta.group_number)
    if cfg.meta.author_id and cfg.meta.author_name:
        parts.append(f"{cfg.meta.author_id} {cfg.meta.author_name}")
    return " / ".join(parts)


def _ask(label: str, default: str = "", *, allow_empty: bool = True) -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        raw = input(f"{label}{suffix}: ").strip()
        value = raw if raw else default
        if value or allow_empty:
            return value
        print("  ! 空欄不可。再入力してください。")


def _ask_optional(label: str, default: str = "", *, hint: str = "空 Enter で省略") -> Optional[str]:
    """空 Enter で None。default があるときは Enter で default を採用。"""
    if default:
        suffix = f" [{default}]"
    else:
        suffix = f" ({hint})"
    raw = input(f"{label}{suffix}: ").strip()
    if not raw and not default:
        return None
    return raw or default


def _ask_yes_no(label: str, default: bool) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    raw = input(f"{label} {suffix}: ").strip().lower()
    if not raw:
        return default
    return raw in ("y", "yes")


def _ask_int(label: str, default: int) -> int:
    while True:
        raw = input(f"{label} [{default}]: ").strip()
        if not raw:
            return default
        try:
            return int(raw)
        except ValueError:
            print("  ! 整数を入力してください。")


def _ask_float(label: str, default: float) -> float:
    while True:
        raw = input(f"{label} [{default}]: ").strip()
        if not raw:
            return default
        try:
            return float(raw)
        except ValueError:
            print("  ! 数値を入力してください。")


def _supports_arrow_tui() -> bool:
    """矢印キー TUI が使えるか判定。Jupyter / piped input / Windows native では False。"""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return False
    if os.name != "posix":
        return False
    try:
        import termios
        termios.tcgetattr(sys.stdin.fileno())
        return True
    except Exception:
        return False


def _read_key_raw() -> str:
    """1 キー読み取り。返り値: 'UP'/'DOWN'/'LEFT'/'RIGHT'/'ENTER'/'ESCAPE'/<char>。

    raw mode で stdin を 1 文字読むのみ。Enter 不要。
    """
    import termios
    import tty

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
        if ch == "\x1b":  # ESC sequence (arrow keys)
            ch2 = sys.stdin.read(1)
            if ch2 == "[":
                ch3 = sys.stdin.read(1)
                return {"A": "UP", "B": "DOWN", "C": "RIGHT", "D": "LEFT"}.get(ch3, "ESCAPE")
            return "ESCAPE"
        if ch in ("\r", "\n"):
            return "ENTER"
        if ch == "\x03":  # Ctrl-C
            raise KeyboardInterrupt
        if ch == "\x04":  # Ctrl-D
            raise EOFError
        return ch
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def _ask_choice_tui(label: str, options: list[tuple[str, str]], default_idx: int = 0) -> str:
    """矢印キー対応の択一プロンプト。"""
    n = len(options)
    print(f"\n{label}")
    print("  (↑↓ で選択 / 1-{} 直接 / Enter で確定)".format(min(n, 9)))

    def render(idx: int) -> None:
        for i, (_v, desc) in enumerate(options):
            marker = "▶" if i == idx else " "
            highlight_open = "\033[1m" if i == idx else ""
            highlight_close = "\033[0m" if i == idx else ""
            sys.stdout.write(f"  {marker} {highlight_open}{desc}{highlight_close}\n")
        sys.stdout.flush()

    def clear_lines(count: int) -> None:
        for _ in range(count):
            sys.stdout.write("\033[A\033[2K")
        sys.stdout.flush()

    idx = default_idx
    render(idx)
    while True:
        key = _read_key_raw()
        if key == "UP":
            idx = (idx - 1) % n
        elif key == "DOWN":
            idx = (idx + 1) % n
        elif key == "ENTER":
            return options[idx][0]
        elif key.isdigit() and 1 <= int(key) <= min(n, 9):
            return options[int(key) - 1][0]
        else:
            continue  # ignore unknown keys, no redraw
        clear_lines(n)
        render(idx)


def _ask_choice(label: str, options: list[tuple[str, str]], default_idx: int = 0) -> str:
    """対話的な択一。TTY なら矢印キー TUI、それ以外は番号入力フォールバック。"""
    if _supports_arrow_tui():
        return _ask_choice_tui(label, options, default_idx)
    # fallback: numbered selection
    print(f"\n{label}")
    for i, (_value, desc) in enumerate(options, start=1):
        marker = "●" if i - 1 == default_idx else "○"
        print(f"  {i}) {marker} {desc}")
    while True:
        raw = input(f"番号 [{default_idx + 1}]: ").strip()
        if not raw:
            return options[default_idx][0]
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print(f"  ! 1〜{len(options)} のいずれかを入力してください。")


def _ask_coauthors(default: list[tuple[str, str]], label: str) -> list[tuple[str, str]]:
    print(f"\n{label} (空 Enter で終了)")
    if default:
        print("  前回値:")
        for i, (sid, name) in enumerate(default, start=1):
            print(f"    {i}. {sid} {name}")
        if _ask_yes_no("  前回値をそのまま使う?", True):
            return default
    result: list[tuple[str, str]] = []
    while True:
        raw = input(f"  {len(result) + 1}人目 (識別子 氏名 / 空 Enter で終了): ").strip()
        if not raw:
            break
        parts = raw.split(maxsplit=1)
        if len(parts) != 2:
            print("    ! 「識別子 氏名」の形式で入力してください。")
            continue
        result.append((parts[0], parts[1]))
    return result


# ---- Stage 1: type → profile → relevant fields with skip --------------


def _ask_field(field_name: str, label: str, cached: Optional[str]) -> Optional[str]:
    """単一フィールドを訊く。cached が None なら hint 表示、空 Enter で None。"""
    return _ask_optional(label, default=cached or "")


def _stage1(cache: dict[str, Any]) -> tuple[ReportType, BuildProfile, ReportMeta]:
    cm = cache.get("meta", {})
    cprofile = cache.get("profile", BuildProfile.MEDIUM.value)
    ctype = cache.get("report_type", ReportType.LAB.value)

    # user_profile を last_inputs より下のレイヤとして合流
    # (last_inputs が空のフィールドのみ user_profile から拾う)
    user_profile = _load_user_profile()
    for k, v in user_profile.items():
        if cm.get(k) in (None, ""):
            cm[k] = v

    print("\n[1/3] レポート種別と重さ")

    # 種別
    rtype_value = _ask_choice(
        "  レポート種別 (titlepage のラベルが切替わる)",
        [
            (ReportType.LAB.value, "実験レポ — 実験題目/実験実施日/指導教員/共同実験者"),
            (ReportType.ASSIGNMENT.value, "課題レポ — 課題名/提出日/担当教員"),
            (ReportType.ESSAY.value, "論文・エッセイ — 題目/執筆日/指導教官"),
            (ReportType.FREE.value, "自由 — 汎用ラベル"),
        ],
        default_idx=[t.value for t in ReportType].index(ctype) if ctype in [t.value for t in ReportType] else 0,
    )
    rtype = ReportType(rtype_value)
    labels = REPORT_TYPE_LABELS[rtype]

    # 重さ
    profile_value = _ask_choice(
        "  ビルド重さ (Ctrl+S 自動ビルド + 訊く項目の幅)",
        [
            (BuildProfile.LIGHT.value, "🚀 軽量 — 文章のみ・短い (訊く項目最小)"),
            (BuildProfile.MEDIUM.value, "🖼 中量 — 標準的なレポート"),
            (BuildProfile.FULL.value, "📚 完全 — 卒論／本格 (全項目)"),
        ],
        default_idx=[p.value for p in BuildProfile].index(cprofile) if cprofile in [p.value for p in BuildProfile] else 1,
    )
    profile = BuildProfile(profile_value)

    # メタデータ収集
    print(f"\n  [メタデータ] {rtype.display_name} × {profile.recipe_name}")
    print("  各項目は空 Enter で省略可 (出力に含めない)\n")

    # フォルダ名 (必須)
    while True:
        folder_name = _ask("  フォルダ名 (必須, 例: R1, essay-01)", "", allow_empty=False)
        try:
            validate_folder_name(folder_name)
            break
        except ValueError as e:
            print(f"  ! {e}")

    default_on_fields = set(PROFILE_META_FIELDS[profile]) - TYPE_SUPPRESSED_FIELDS[rtype]

    meta_kwargs: dict[str, Any] = {"folder_name": folder_name}

    field_label_map = {
        "title": labels.title,
        "author_name": labels.author_name,
        "author_id": labels.author_id,
        "activity_date": labels.activity_date,
        "advisor": labels.advisor,
        "group_number": labels.group_number,
        "header_right": "右ヘッダー",
        "report_series": "シリーズ名 (大タイトル)",
    }

    for fname in ALL_OPTIONAL_META_FIELDS:
        if fname == "coauthors":
            continue
        if fname in TYPE_SUPPRESSED_FIELDS[rtype]:
            continue
        if fname not in default_on_fields:
            continue
        cached_value = cm.get(fname) or ""
        meta_kwargs[fname] = _ask_optional(f"  {field_label_map[fname]}", default=cached_value)

    if "coauthors" in default_on_fields and "coauthors" not in TYPE_SUPPRESSED_FIELDS[rtype]:
        coauthors_raw = cm.get("coauthors", [])
        coauthors_default = [tuple(p) for p in coauthors_raw if len(p) == 2]
        meta_kwargs["coauthors"] = _ask_coauthors(coauthors_default, labels.coauthors)
    else:
        meta_kwargs["coauthors"] = []

    # 追加項目 (デフォルト OFF だが ON にできる)
    extra_candidates = [
        f for f in ALL_OPTIONAL_META_FIELDS
        if f not in default_on_fields and f not in TYPE_SUPPRESSED_FIELDS[rtype]
    ]
    if extra_candidates:
        labels_for_extra = ", ".join(
            field_label_map.get(f, f) if f != "coauthors" else labels.coauthors
            for f in extra_candidates
        )
        print(f"\n  デフォルト OFF: {labels_for_extra}")
        if _ask_yes_no("  追加で入力する項目あり?", False):
            for fname in extra_candidates:
                if fname == "coauthors":
                    if _ask_yes_no(f"    {labels.coauthors} を追加?", False):
                        meta_kwargs["coauthors"] = _ask_coauthors([], labels.coauthors)
                    continue
                value = _ask_optional(f"    {field_label_map[fname]}", default="")
                if value is not None:
                    meta_kwargs[fname] = value

    meta = ReportMeta(**meta_kwargs)
    return rtype, profile, meta


# ---- Stage 2: layout (現在値表示 → Y 即承認 / n で個別編集) ----------


def _stage2_layout(cache: dict[str, Any]) -> ReportLayout:
    cl = cache.get("layout", {})
    layout = ReportLayout(**{k: cl[k] for k in cl if k in ReportLayout.__dataclass_fields__})

    print("\n[2/3] レイアウト")
    print(f"  紙サイズ      : {layout.paper_size}")
    print(f"  フォントサイズ: {layout.font_size}")
    print(f"  余白 (mm)     : top={layout.margin_top} bottom={layout.margin_bottom} "
          f"left={layout.margin_left} right={layout.margin_right}")
    print(f"  行間          : {layout.baselinestretch}")
    print(f"  メインフォント: {layout.main_font}")
    print(f"  段組          : {layout.columns}段組")
    print(f"  リンク色      : link={layout.link_color} cite={layout.cite_color} url={layout.url_color}")
    if _ask_yes_no("  この設定でOK?", True):
        return layout

    layout.paper_size = _ask_choice(
        "  紙サイズ", [(s, s) for s in _PAPER_SIZES],
        default_idx=_PAPER_SIZES.index(layout.paper_size) if layout.paper_size in _PAPER_SIZES else 1,
    )
    layout.font_size = _ask_choice(
        "  フォントサイズ", [(s, s) for s in _FONT_SIZES],
        default_idx=_FONT_SIZES.index(layout.font_size) if layout.font_size in _FONT_SIZES else 2,
    )
    layout.margin_top = _ask_int("  余白 上 (mm)", layout.margin_top)
    layout.margin_bottom = _ask_int("  余白 下 (mm)", layout.margin_bottom)
    layout.margin_left = _ask_int("  余白 左 (mm)", layout.margin_left)
    layout.margin_right = _ask_int("  余白 右 (mm)", layout.margin_right)
    layout.baselinestretch = _ask_float("  行間", layout.baselinestretch)
    layout.main_font = _ask("  メインフォント", layout.main_font)
    layout.columns = int(_ask_choice(
        "  段組", [("1", "1段組"), ("2", "2段組")],
        default_idx=0 if layout.columns == 1 else 1,
    ))
    layout.link_color = _ask("  リンク色 (linkcolor)", layout.link_color)
    layout.cite_color = _ask("  引用色 (citecolor)", layout.cite_color)
    layout.url_color = _ask("  URL色 (urlcolor)", layout.url_color)
    return layout


# ---- Stage 3: features (現在の type+profile デフォルトを表示 → Y 承認) ---


def _stage3_features(
    cache: dict[str, Any], report_type: ReportType, profile: BuildProfile, has_coauthors: bool
) -> ReportFeatures:
    base = default_features_for(report_type, profile)
    cf = cache.get("features", {})
    for k in ("main_filename", "abstract", "toc_depth", "bib_style"):
        if k in cf:
            setattr(base, k, cf[k])

    pkg_summary = _packages_summary(base.packages)
    print("\n[3/3] 詳細オプション")
    print(f"  タイトルページ          : {base.titlepage}")
    if base.titlepage:
        print(f"    受付/受付日/評点 枠   : {base.titlepage_grade_box}")
        print(f"    提出日 行             : {base.submission_date_row}")
    print(f"  目次                    : {base.table_of_contents} (depth={base.toc_depth})")
    print(f"  概要 (abstract)         : {base.abstract}")
    print(f"  章構成スケルトン        : {base.body_template}")
    print(f"  参考文献                : {base.bibliography} (style={base.bib_style})")
    print(f"  パッケージ              : {pkg_summary}")
    print(f"  メインファイル名        : {base.main_filename}")
    if _ask_yes_no("  この設定でOK?", True):
        return base

    base.titlepage = _ask_yes_no("  タイトルページを生成?", base.titlepage)
    if base.titlepage:
        base.titlepage_grade_box = _ask_yes_no("    「受付/受付日/評点」枠?", base.titlepage_grade_box)
        base.submission_date_row = _ask_yes_no("    「提出日: \\today」行を出す?", base.submission_date_row)
    base.table_of_contents = _ask_yes_no("  目次?", base.table_of_contents)
    if base.table_of_contents:
        base.toc_depth = _ask_int("    目次の深さ", base.toc_depth)
    base.abstract = _ask_yes_no("  概要(abstract)?", base.abstract)
    base.body_template = _ask_choice(
        "  章構成スケルトン",
        [
            ("experiment", "実験レポ (目的/方法/結果/考察/結論)"),
            ("assignment", "課題型 (問題1/2/3)"),
            ("freeform", "自由 (空)"),
        ],
        default_idx=_BODY_TEMPLATES.index(base.body_template),
    )
    base.bibliography = _ask_yes_no("  参考文献?", base.bibliography)
    if base.bibliography:
        base.bib_style = _ask_choice(
            "    bibstyle",
            [(s, s) for s in _BIB_STYLES],
            default_idx=_BIB_STYLES.index(base.bib_style),
        )

    base.packages = _ask_packages(base.packages, report_type)

    while True:
        candidate = _ask("  メインファイル名", base.main_filename)
        try:
            validate_main_filename(candidate)
            base.main_filename = candidate
            break
        except ValueError as e:
            print(f"    ! {e}")
    return base


def _packages_summary(pkg: PackageOptions) -> str:
    on = [k for k, v in asdict(pkg).items() if v]
    return ", ".join(on) if on else "(全 OFF)"


def _ask_packages(current: PackageOptions, report_type: ReportType) -> PackageOptions:
    """パッケージ選択: プリセット → カスタムへフォールバック。"""
    default_preset: PackagePreset = default_package_preset_for(report_type)
    preset_value = _ask_choice(
        "  パッケージプリセット",
        [
            ("humanities", "文系・エッセイ — 数式系 OFF / 図表 OFF"),
            ("science", "理工系・実験 — 数式 + 図表 + アルゴリズム"),
            ("programming", "プログラミング — 上記 + minted"),
            ("full", "フル装備 — オプション含めほぼ全部 ON"),
            ("custom", "カスタム — 個別に選ぶ"),
        ],
        default_idx={"humanities": 0, "science": 1, "programming": 2, "full": 3}.get(default_preset, 1),
    )
    if preset_value != "custom":
        return PACKAGE_PRESETS[preset_value]  # type: ignore[index]

    print("\n  カスタムパッケージ選択:")
    pkg = PackageOptions(**asdict(current))
    pkg.math_basic = _ask_yes_no("    数式 (amsmath/amssymb/amsfonts/mathtools)", pkg.math_basic)
    pkg.siunitx = _ask_yes_no("    単位記号 (siunitx, 重い)", pkg.siunitx)
    pkg.figures = _ask_yes_no("    図 (graphicx/float)", pkg.figures)
    pkg.multicol = _ask_yes_no("    多段組 (multicol)", pkg.multicol)
    pkg.algorithm2e = _ask_yes_no("    疑似コード (algorithm2e)", pkg.algorithm2e)
    pkg.minted = _ask_yes_no("    コードハイライト (minted, 要 --shell-escape)", pkg.minted)
    pkg.listings = _ask_yes_no("    コード軽量版 (listings)", pkg.listings)
    pkg.pdfpages = _ask_yes_no("    PDF全体挿入 (pdfpages)", pkg.pdfpages)
    pkg.mdframed = _ask_yes_no("    枠囲み (mdframed)", pkg.mdframed)
    pkg.media9 = _ask_yes_no("    動画埋込 (media9, ニッチ)", pkg.media9)
    return pkg


def quick_prompt_from_preset(
    preset_cfg: ReportConfig, re_prompt_fields: list[str], *, preset_name: str = ""
) -> ReportConfig:
    """preset を起点に再入力フィールドだけ訊いて新しい cfg を返す。"""
    print(f"\n[クイック入力] プリセット 「{preset_name}」 を読込")
    print(f"  再入力するフィールド: {', '.join(re_prompt_fields) or '(なし)'}")
    print("  (Enter で preset の値を維持。空欄入力で None 化)\n")

    labels = REPORT_TYPE_LABELS[preset_cfg.report_type]
    field_label_map = {
        "title": labels.title,
        "author_name": labels.author_name,
        "author_id": labels.author_id,
        "activity_date": labels.activity_date,
        "advisor": labels.advisor,
        "group_number": labels.group_number,
        "header_right": "右ヘッダー",
        "report_series": "シリーズ名",
    }

    new_meta = ReportMeta(**asdict(preset_cfg.meta))
    new_meta.coauthors = list(preset_cfg.meta.coauthors)

    for fname in re_prompt_fields:
        if fname == "folder_name":
            while True:
                folder = _ask("  フォルダ名 (必須, 例: R1)", "", allow_empty=False)
                try:
                    validate_folder_name(folder)
                    new_meta.folder_name = folder
                    break
                except ValueError as e:
                    print(f"  ! {e}")
            continue
        if fname == "coauthors":
            new_meta.coauthors = _ask_coauthors(list(preset_cfg.meta.coauthors), labels.coauthors)
            continue
        if fname not in field_label_map:
            continue
        current = getattr(preset_cfg.meta, fname, None) or ""
        new_value = _ask_optional(f"  {field_label_map[fname]}", default=current)
        setattr(new_meta, fname, new_value)

    return ReportConfig(
        meta=new_meta,
        report_type=preset_cfg.report_type,
        layout=preset_cfg.layout,
        features=preset_cfg.features,
        profile=preset_cfg.profile,
    )


def _select_preset_or_new() -> tuple[str, str]:
    """プリセット選択メニュー。返り値: ('preset', name) / ('new', '')。

    プリセットが 1 つも無ければ ('new', '') を即返す。
    """
    presets = list_presets()
    if not presets:
        return ("new", "")

    options: list[tuple[str, str]] = []
    for name in presets:
        options.append((f"preset:{name}", f"プリセット 「{name}」 — {preset_summary(name)}"))
    options.append(("new", "[新規入力]"))
    choice = _ask_choice("起動モード", options, default_idx=0)
    if choice == "new":
        return ("new", "")
    return ("preset", choice[len("preset:"):])


def prompt_config_interactive(
    *,
    use_cache: bool = True,
    preset_name: Optional[str] = None,
) -> ReportConfig:
    cache = _load_cache() if use_cache else {}
    print("=" * 60)
    print(" 新規レポート生成 (latex-report-template)")
    print("=" * 60)

    # プリセット選択 (--preset 指定時は menu スキップ)
    if preset_name:
        preset_cfg, re_prompt_fields = load_preset(preset_name)
        return quick_prompt_from_preset(preset_cfg, re_prompt_fields, preset_name=preset_name)

    mode, name = _select_preset_or_new()
    if mode == "preset":
        preset_cfg, re_prompt_fields = load_preset(name)
        return quick_prompt_from_preset(preset_cfg, re_prompt_fields, preset_name=name)

    # 新規入力フロー
    rtype, profile, meta = _stage1(cache)
    layout = _stage2_layout(cache)
    features = _stage3_features(cache, rtype, profile, has_coauthors=bool(meta.coauthors))
    return ReportConfig(
        report_type=rtype, meta=meta, layout=layout, features=features, profile=profile,
    )


def _ask_re_prompt_fields(default: list[str]) -> list[str]:
    """preset 保存時の再入力フィールド選択。"""
    print("\n  再入力フィールド (preset 読込時に毎回訊く)")
    print(f"  デフォルト: {', '.join(default)}")
    if _ask_yes_no("  デフォルトのまま使う?", True):
        return list(default)
    print("\n  各候補について y/N で選択:")
    selected: list[str] = []
    for f in ALL_RE_PROMPT_CANDIDATES:
        keep = (f in default)
        if _ask_yes_no(f"    {f} を再入力フィールドにする?", keep):
            selected.append(f)
    return selected


def open_in_vscode(path: Path) -> bool:
    """`code <path>` を非ブロッキングで起動。code 不在なら False を返す。

    返り値:
        True  起動コマンドを発行できた (実際に開いたかは VSCode 側次第)
        False `code` コマンドが見つからない / 起動に失敗
    """
    import shutil
    import subprocess

    code = shutil.which("code")
    if not code:
        return False
    try:
        subprocess.Popen(
            [code, str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True
    except OSError:
        return False


def _build_config_no_prompt(
    preset_name: str,
    *,
    folder_name: str,
    title: Optional[str] = None,
    activity_date: Optional[str] = None,
    header_right: Optional[str] = None,
    advisor: Optional[str] = None,
) -> ReportConfig:
    """対話なしでプリセット + 上書き値から ReportConfig を組み立てる。"""
    preset_cfg, _ = load_preset(preset_name)
    validate_folder_name(folder_name)

    new_meta = ReportMeta(**asdict(preset_cfg.meta))
    new_meta.coauthors = list(preset_cfg.meta.coauthors)
    new_meta.folder_name = folder_name
    if title is not None:
        new_meta.title = title or None
    if activity_date is not None:
        new_meta.activity_date = activity_date or None
    if header_right is not None:
        new_meta.header_right = header_right or None
    if advisor is not None:
        new_meta.advisor = advisor or None

    return ReportConfig(
        meta=new_meta,
        report_type=preset_cfg.report_type,
        layout=preset_cfg.layout,
        features=preset_cfg.features,
        profile=preset_cfg.profile,
    )


def export_preset(name: str, dest: Optional[Path] = None) -> str:
    """プリセットを文字列として返す。dest 指定時はそのファイルに書き出し。

    dest の拡張子で出力フォーマットが決まる (.yaml/.yml/.json)。
    dest 未指定時は YAML (pyyaml あれば) / JSON (なければ) で stdout 用に返す。
    """
    data, src_path = _read_config_file(_preset_stem(name))
    if src_path is None:
        raise FileNotFoundError(
            f"プリセット '{name}' が見つかりません: {_preset_stem(name)}.*"
        )
    if dest is None:
        text, _ = _dumps(data)
        return text
    dest_ext = dest.suffix.lower()
    if dest_ext in (".yaml", ".yml"):
        if not _HAS_YAML:
            raise RuntimeError("YAML 形式の書き出しには pyyaml が必要")
        text = _yaml.safe_dump(  # type: ignore[union-attr]
            data, allow_unicode=True, sort_keys=False,
            default_flow_style=False, indent=2,
        )
    elif dest_ext == ".json":
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    else:
        # 拡張子不明なら現在のデフォルト (YAML 優先)
        text, _ = _dumps(data)
    dest.write_text(text, encoding="utf-8")
    return text


def import_preset(src: Path, *, as_name: Optional[str] = None) -> Path:
    """外部の preset ファイル (yaml/yml/json) を読込んで presets/ に保存。"""
    src = Path(src)
    if not src.exists():
        raise FileNotFoundError(f"インポート元が見つかりません: {src}")
    ext = src.suffix.lower()
    if ext not in _CONFIG_EXTS:
        raise ValueError(
            f"未対応の拡張子: {ext} (対応: {', '.join(_CONFIG_EXTS)})"
        )
    data = _loads(src.read_text(encoding="utf-8"), ext)
    name = as_name or data.get("name") or src.stem
    if "meta" not in data or "layout" not in data or "features" not in data:
        raise ValueError(f"プリセット構造が不正 (meta/layout/features 必須): {src}")
    dest = _write_config_file(_preset_stem(name), data)
    # 再読込で動作確認
    load_preset(name)
    return dest


def delete_preset(name: str) -> bool:
    """プリセットを削除 (yaml/yml/json のいずれを残してても全部消す)。成功 True / 不在 False。"""
    stem = _preset_stem(name)
    deleted = False
    for ext in _CONFIG_EXTS:
        p = stem.with_suffix(ext)
        if p.exists():
            p.unlink()
            deleted = True
    return deleted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="新規 LaTeX レポートを対話的に生成")
    parser.add_argument("--dest", default="reports")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument(
        "--open", dest="open_after", action="store_true", default=None,
        help="生成後に `code <folder>` で VSCode を開く (確認なし)",
    )
    parser.add_argument(
        "--no-open", dest="open_after", action="store_false",
        help="生成後の VSCode 起動プロンプトをスキップ",
    )
    parser.add_argument(
        "--list-presets", action="store_true",
        help="保存済みプリセット一覧を表示して終了",
    )
    parser.add_argument(
        "--preset", default=None,
        help="プリセット名を指定して短縮入力 (再入力フィールドだけ訊く)",
    )
    parser.add_argument(
        "--save-preset", default=None,
        help="生成成功後にこの名前でプリセットとして保存",
    )
    parser.add_argument(
        "--no-prompt", action="store_true",
        help="対話なし。--preset と override flag のみで生成",
    )
    parser.add_argument("--folder-name", default=None, help="--no-prompt 時の folder_name")
    parser.add_argument("--title", default=None, help="override: title")
    parser.add_argument("--activity-date", default=None, help="override: activity_date")
    parser.add_argument("--header-right", default=None, help="override: header_right")
    parser.add_argument("--advisor", default=None, help="override: advisor")
    parser.add_argument(
        "--export-preset", default=None, metavar="NAME",
        help="プリセットを JSON で stdout に出力 (パイプ可)",
    )
    parser.add_argument(
        "--export-to", default=None, metavar="PATH",
        help="--export-preset と併用: ファイルに書き出す",
    )
    parser.add_argument(
        "--import-preset", default=None, metavar="PATH",
        help="JSON ファイルをプリセットとして取り込み",
    )
    parser.add_argument(
        "--as-name", default=None, metavar="NAME",
        help="--import-preset と併用: 保存名を指定 (省略時は JSON 内の name)",
    )
    parser.add_argument(
        "--delete-preset", default=None, metavar="NAME",
        help="プリセット削除",
    )
    args = parser.parse_args(argv)

    # --- 一発系コマンド (生成しない) ---
    if args.list_presets:
        names = list_presets()
        if not names:
            print(f"プリセット未保存 ({_PRESETS_DIR})")
            return 0
        print(f"保存済みプリセット ({_PRESETS_DIR}):")
        for n in names:
            print(f"  - {n:20} {preset_summary(n)}")
        return 0

    if args.export_preset:
        try:
            text = export_preset(
                args.export_preset,
                dest=Path(args.export_to) if args.export_to else None,
            )
        except FileNotFoundError as e:
            print(f"[error] {e}", file=sys.stderr)
            return 1
        if args.export_to:
            print(f"✓ {args.export_preset} を書き出しました: {args.export_to}")
        else:
            print(text)
        return 0

    if args.import_preset:
        try:
            dest = import_preset(Path(args.import_preset), as_name=args.as_name)
        except (FileNotFoundError, ValueError, json.JSONDecodeError) as e:
            print(f"[error] {e}", file=sys.stderr)
            return 1
        print(f"✓ プリセット取り込み: {dest}")
        return 0

    if args.delete_preset:
        if delete_preset(args.delete_preset):
            print(f"✓ プリセット削除: {args.delete_preset}")
            return 0
        print(f"[error] プリセット '{args.delete_preset}' が見つかりません", file=sys.stderr)
        return 1

    # --- 設定組み立て ---
    if args.no_prompt:
        if not args.preset:
            print("[error] --no-prompt は --preset と併用必須", file=sys.stderr)
            return 2
        if not args.folder_name:
            print("[error] --no-prompt は --folder-name 必須", file=sys.stderr)
            return 2
        try:
            config = _build_config_no_prompt(
                args.preset,
                folder_name=args.folder_name,
                title=args.title,
                activity_date=args.activity_date,
                header_right=args.header_right,
                advisor=args.advisor,
            )
        except (FileNotFoundError, ValueError) as e:
            print(f"[error] {e}", file=sys.stderr)
            return 1
    else:
        try:
            config = prompt_config_interactive(
                use_cache=not args.no_cache, preset_name=args.preset,
            )
        except FileNotFoundError as e:
            print(f"[error] {e}", file=sys.stderr)
            return 1

    try:
        result = generate_report(config, dest_root=args.dest, force=args.force)
    except FileExistsError as e:
        print(f"\n[error] {e}", file=sys.stderr)
        return 1

    _save_cache(config)
    _save_user_profile(config.meta)

    print("\n生成しました:")
    print(f"  種別     : {config.report_type.display_name}")
    print(f"  プロファイル: {config.profile.recipe_name}")
    print(f"  フォルダ : {result.path}")
    print(f"  ファイル : {len(result.files_written)} 個")
    for f in result.files_written:
        print(f"           {f}")

    # プリセット保存
    if args.save_preset:
        preset_path = save_preset(args.save_preset, config)
        print(f"\n  ✓ プリセット 「{args.save_preset}」 を保存: {preset_path}")
    elif (not args.no_prompt) and args.preset is None and _ask_yes_no(
        "\nこの設定をプリセットとして保存?", False
    ):
        name = _ask("  プリセット名", "", allow_empty=False)
        re_prompt = _ask_re_prompt_fields(list(DEFAULT_RE_PROMPT_FIELDS))
        preset_path = save_preset(name, config, re_prompt_fields=re_prompt)
        print(f"  ✓ プリセット 「{name}」 を保存: {preset_path}")

    # VSCode で開く
    should_open: bool
    if args.open_after is None:
        if args.no_prompt:
            should_open = False  # プロンプト出さない: 明示 --open 必要
        else:
            should_open = _ask_yes_no("\nVSCode で開きますか?", True)
    else:
        should_open = args.open_after
    if should_open:
        if open_in_vscode(result.path):
            print(f"  ✓ code {result.path} を起動しました")
        else:
            print(f"  ! `code` コマンドが見つかりません。手動で実行してください:")
            print(f"    code {result.path}")
    else:
        print(f"\nVSCode で開く: code {result.path}")
    print("Ctrl+S でビルドが走ります。Ctrl+Shift+Alt+S で recipe 切替。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# verified: unbuffered
