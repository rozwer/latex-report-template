"""Build new_report.ipynb from cell sources defined here.

Run from repo root: python3 scripts/build_notebook.py
This regenerates new_report.ipynb. Edit cells in this file, not the .ipynb.
"""

from __future__ import annotations
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)


def md(src: str) -> dict:
    return {
        "cell_type": "markdown",
        "metadata": {},
        "source": src.splitlines(keepends=True) or [""],
    }


def code(src: str) -> dict:
    return {
        "cell_type": "code",
        "metadata": {},
        "execution_count": None,
        "outputs": [],
        "source": src.splitlines(keepends=True) or [""],
    }


CELLS = [
    md("""# 新規 LaTeX レポート生成 (Notebook 版)

`new_report.py` の純関数を呼び出してレポートを生成します。

このノートブックには **2 つの入力方式** が含まれています:

- **A. 対話形式 (CLI と同じフロー)** — `input()` でセル下に質問が順次表示されます。
- **B. ウィザード形式 (トグル + フォーム)** — `ipywidgets` のトグルとテキスト入力。
  3 段階の縦長レイアウト + 「生成」ボタン。

どちらか好きな方を使ってください。生成後に **`code <folder>` で VSCode を自動起動**します。
"""),

    md("""## 1. セットアップ"""),

    code("""import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from new_report import (
    ReportType, ReportMeta, ReportLayout, ReportFeatures,
    PackageOptions, PACKAGE_PRESETS, BuildProfile, ReportConfig,
    REPORT_TYPE_LABELS,
    generate_report, default_features_for, default_package_preset_for,
    prompt_config_interactive, _save_cache, _save_user_profile, open_in_vscode,
    list_presets, load_preset, save_preset, delete_preset,
    DEFAULT_RE_PROMPT_FIELDS, ALL_RE_PROMPT_CANDIDATES,
    render_main_tex, render_variables_tex, render_preamble_tex,
    render_titlepage_tex, render_vscode_settings, render_latexmkrc,
)
print('Imports OK. Working directory:', Path.cwd())"""),

    md("""## A. 対話形式（CLI と同じフロー）

下のセルを実行すると、CLI 版と同じ 3 段階の対話が始まります。
各質問の入力ボックスがセル下部に出るので入力 → Enter で進みます。

- **Stage 1**: レポート種別 → 重さ → メタデータ (空 Enter で省略可)
- **Stage 2**: レイアウト (現在値表示 → Y で承認 / n で個別編集)
- **Stage 3**: 詳細 + パッケージ (同上)

前回入力値は `~/.config/latex-report-template/last_inputs.json` に保存され、
2 回目以降は Enter 連打で再利用できます。"""),

    code("""# ↓ 実行するとセル下部に入力ボックスが順次表示される
cfg = prompt_config_interactive(use_cache=True)
print('\\n設定組み立て完了:')
print(f'  種別     : {cfg.report_type.display_name}')
print(f'  プロファイル: {cfg.profile.recipe_name}')
print(f'  フォルダ : {cfg.meta.folder_name}')"""),

    md("""### 生成 + VSCode 自動起動 (対話版)"""),

    code("""result = generate_report(cfg, dest_root='reports', force=False)
_save_cache(cfg)

print(f'生成完了: {result.path}')
for f in result.files_written:
    print(f'  ✓ {f}')

if open_in_vscode(result.path):
    print(f'\\n✓ VSCode を起動: code {result.path}')
else:
    print(f'\\n! `code` コマンド未検出。手動で: code {result.path}')"""),

    md("""---

## B. ウィザード形式（トグル + フォーム + ボタン）

`pip install ipywidgets` が必要。3 段階のセクションが縦に並び、選択肢はすべてトグルボタン。
最後の「生成」ボタンで一気にファイル書き出し + VSCode 起動。"""),

    md("""### B-0. プリセット選択 (任意)

保存済みプリセットがあれば、ここで読込んでフォームに値を流し込めます。
保存は B-5 の生成セルから。"""),

    code("""import ipywidgets as widgets
from IPython.display import display, clear_output, Markdown, HTML

def _refresh_preset_dropdown():
    names = list_presets()
    options = [('(プリセットなし、新規入力)', '')] + [(n, n) for n in names]
    preset_select.options = options
    preset_select.value = ''

preset_select = widgets.Dropdown(
    options=[('(プリセットなし、新規入力)', '')],
    value='', description='プリセット:', style={'description_width': '90px'},
)
load_preset_btn = widgets.Button(description='読込', button_style='info', icon='upload')
preset_status = widgets.Output()

def on_load_preset(_btn):
    name = preset_select.value
    with preset_status:
        clear_output()
        if not name:
            print('プリセット未選択')
            return
        try:
            cfg, re_prompt = load_preset(name)
        except Exception as e:
            print(f'[error] {e}')
            return
        # フォームに流し込む (各 widget はあとで定義されるが、後から再実行すれば上書き反映)
        try:
            w_type.value = cfg.report_type.value
            w_profile.value = cfg.profile.value
            w_folder.value = cfg.meta.folder_name or ''
            w_title.value = cfg.meta.title or ''
            w_author_name.value = cfg.meta.author_name or ''
            w_author_id.value = cfg.meta.author_id or ''
            w_activity_date.value = cfg.meta.activity_date or ''
            w_advisor.value = cfg.meta.advisor or ''
            w_group.value = cfg.meta.group_number or ''
            w_coauthors.value = '\\n'.join(f'{sid} {nm}' for sid, nm in cfg.meta.coauthors)
            w_header_right.value = cfg.meta.header_right or ''
            w_report_series.value = cfg.meta.report_series or ''
            w_paper.value = cfg.layout.paper_size
            w_font_size.value = cfg.layout.font_size
            w_columns.value = cfg.layout.columns
            w_margin_top.value = cfg.layout.margin_top
            w_margin_bottom.value = cfg.layout.margin_bottom
            w_margin_left.value = cfg.layout.margin_left
            w_margin_right.value = cfg.layout.margin_right
            w_baseline.value = cfg.layout.baselinestretch
            w_main_font.value = cfg.layout.main_font
            w_link.value = cfg.layout.link_color
            w_cite.value = cfg.layout.cite_color
            w_url.value = cfg.layout.url_color
            w_titlepage.value = cfg.features.titlepage
            w_grade_box.value = cfg.features.titlepage_grade_box
            w_subm_date.value = cfg.features.submission_date_row
            w_toc.value = cfg.features.table_of_contents
            w_toc_depth.value = cfg.features.toc_depth
            w_abstract.value = cfg.features.abstract
            w_body.value = cfg.features.body_template
            w_bibliography.value = cfg.features.bibliography
            w_bib_style.value = cfg.features.bib_style
            w_main_filename.value = cfg.features.main_filename
            # packages → preset 推定
            pkg = cfg.features.packages
            for preset_name in ('humanities', 'science', 'programming', 'full'):
                if PACKAGE_PRESETS[preset_name].__dict__ == pkg.__dict__:
                    w_pkg_preset.value = preset_name
                    break
            else:
                w_pkg_preset.value = 'custom'
                w_pkg_math.value = pkg.math_basic
                w_pkg_siunitx.value = pkg.siunitx
                w_pkg_figures.value = pkg.figures
                w_pkg_multicol.value = pkg.multicol
                w_pkg_algo2e.value = pkg.algorithm2e
                w_pkg_minted.value = pkg.minted
                w_pkg_listings.value = pkg.listings
                w_pkg_pdfpages.value = pkg.pdfpages
                w_pkg_mdframed.value = pkg.mdframed
                w_pkg_media9.value = pkg.media9
            print(f'✓ プリセット 「{name}」 を読込みました')
            print(f'  推奨再入力フィールド: {re_prompt}')
        except NameError as e:
            print(f'[note] フォーム widget が未定義: {e}')
            print('  → 下の B-1〜B-3 セルを先に実行してから再度「読込」ボタンを押してください')

load_preset_btn.on_click(on_load_preset)

_refresh_preset_dropdown()
display(widgets.HBox([preset_select, load_preset_btn]), preset_status)"""),

    md("""### B-1. Stage 1: 種別・重さ・メタデータ"""),

    code("""import ipywidgets as widgets
from IPython.display import display, clear_output, Markdown, HTML

w_type = widgets.ToggleButtons(
    options=[('実験レポ', 'lab'), ('課題レポ', 'assignment'),
             ('論文・エッセイ', 'essay'), ('自由', 'free')],
    value='lab', description='種別:',
    style={'description_width': '90px', 'button_width': '120px'},
)
w_profile = widgets.ToggleButtons(
    options=[('🚀 軽量', 'light'), ('🖼 中量', 'medium'), ('📚 完全', 'full')],
    value='medium', description='重さ:',
    style={'description_width': '90px', 'button_width': '110px'},
)

w_folder = widgets.Text(value='R1', description='フォルダ名*:',
                        style={'description_width': '110px'})
w_title = widgets.Text(description='タイトル:', placeholder='例: ホール効果',
                       style={'description_width': '110px'})
w_author_name = widgets.Text(description='氏名:',
                             style={'description_width': '110px'})
w_author_id = widgets.Text(description='学籍番号:',
                           style={'description_width': '110px'})
w_activity_date = widgets.Text(description='実施日:', placeholder='例: 2026-05-15',
                               style={'description_width': '110px'})
w_advisor = widgets.Text(description='担当者:',
                         style={'description_width': '110px'})
w_group = widgets.Text(description='班番号:',
                       style={'description_width': '110px'})
w_coauthors = widgets.Textarea(
    description='共著者:', placeholder='1行1人 (例: 082300001 佐藤 花子)',
    rows=3, style={'description_width': '110px'},
)
w_header_right = widgets.Text(description='右ヘッダー:',
                              style={'description_width': '110px'})
w_report_series = widgets.Text(description='シリーズ名:',
                               placeholder='例: 電気・電子工学実験報告書',
                               style={'description_width': '110px'})

stage1 = widgets.VBox([
    widgets.HTML('<h3>Stage 1: 種別・重さ・メタデータ</h3>'
                 '<p style="color:#666"><b>* = 必須</b>。空欄は出力に含まれません。</p>'),
    w_type, w_profile, w_folder, w_title, w_author_name, w_author_id,
    w_activity_date, w_advisor, w_group, w_coauthors,
    w_header_right, w_report_series,
])
display(stage1)"""),

    md("""### B-2. Stage 2: レイアウト"""),

    code("""w_paper = widgets.ToggleButtons(
    options=['a3paper', 'a4paper', 'b5paper', 'letterpaper'],
    value='a4paper', description='紙サイズ:',
    style={'description_width': '110px', 'button_width': '110px'},
)
w_font_size = widgets.ToggleButtons(
    options=['9pt', '10pt', '11pt', '12pt'], value='11pt',
    description='フォントサイズ:',
    style={'description_width': '110px', 'button_width': '70px'},
)
w_columns = widgets.ToggleButtons(
    options=[('1段組', 1), ('2段組', 2)], value=1, description='段組:',
    style={'description_width': '110px', 'button_width': '90px'},
)

w_margin_top = widgets.IntText(value=30, description='余白 上 (mm):',
                               style={'description_width': '110px'})
w_margin_bottom = widgets.IntText(value=30, description='余白 下 (mm):',
                                  style={'description_width': '110px'})
w_margin_left = widgets.IntText(value=25, description='余白 左 (mm):',
                                style={'description_width': '110px'})
w_margin_right = widgets.IntText(value=25, description='余白 右 (mm):',
                                 style={'description_width': '110px'})
w_baseline = widgets.FloatText(value=1.5, description='行間:',
                               style={'description_width': '110px'})
w_main_font = widgets.Text(value='Times New Roman', description='メインフォント:',
                           style={'description_width': '110px'})
w_link = widgets.Text(value='blue', description='link 色:',
                      style={'description_width': '110px'})
w_cite = widgets.Text(value='red', description='cite 色:',
                      style={'description_width': '110px'})
w_url = widgets.Text(value='green', description='url 色:',
                     style={'description_width': '110px'})

stage2 = widgets.VBox([
    widgets.HTML('<h3>Stage 2: レイアウト</h3>'),
    w_paper, w_font_size, w_columns,
    w_margin_top, w_margin_bottom, w_margin_left, w_margin_right,
    w_baseline, w_main_font,
    w_link, w_cite, w_url,
])
display(stage2)"""),

    md("""### B-3. Stage 3: 詳細 + パッケージ"""),

    code("""w_titlepage = widgets.Checkbox(value=True, description='タイトルページを生成')
w_grade_box = widgets.Checkbox(value=True, description='受付/受付日/評点 枠')
w_subm_date = widgets.Checkbox(value=True, description='提出日 行 (\\\\today)')
w_toc = widgets.Checkbox(value=True, description='目次')
w_toc_depth = widgets.IntSlider(value=2, min=1, max=4, description='目次深さ:',
                                style={'description_width': '110px'})
w_abstract = widgets.Checkbox(value=False, description='概要 (abstract)')
w_body = widgets.ToggleButtons(
    options=[('実験レポ', 'experiment'), ('課題型', 'assignment'), ('自由', 'freeform')],
    value='experiment', description='章構成:',
    style={'description_width': '110px', 'button_width': '110px'},
)
w_bibliography = widgets.Checkbox(value=False, description='参考文献')
w_bib_style = widgets.ToggleButtons(
    options=['junsrt', 'plain', 'unsrt', 'abbrv', 'ieeetr'],
    value='junsrt', description='bibstyle:',
    style={'description_width': '110px', 'button_width': '85px'},
)
w_main_filename = widgets.Text(value='main.tex', description='メインファイル名:',
                               style={'description_width': '130px'})

w_pkg_preset = widgets.ToggleButtons(
    options=[
        ('文系・エッセイ', 'humanities'),
        ('理工系・実験', 'science'),
        ('プログラミング', 'programming'),
        ('フル装備', 'full'),
        ('カスタム', 'custom'),
    ],
    value='science', description='プリセット:',
    style={'description_width': '110px', 'button_width': '130px'},
)

w_pkg_math = widgets.Checkbox(value=True, description='数式 (amsmath/amssymb/amsfonts/mathtools)')
w_pkg_siunitx = widgets.Checkbox(value=True, description='単位 (siunitx, 重い)')
w_pkg_figures = widgets.Checkbox(value=True, description='図 (graphicx/float)')
w_pkg_multicol = widgets.Checkbox(value=True, description='多段組 (multicol)')
w_pkg_algo2e = widgets.Checkbox(value=True, description='疑似コード (algorithm2e)')
w_pkg_minted = widgets.Checkbox(value=False, description='minted (要 --shell-escape)')
w_pkg_listings = widgets.Checkbox(value=False, description='listings')
w_pkg_pdfpages = widgets.Checkbox(value=False, description='pdfpages')
w_pkg_mdframed = widgets.Checkbox(value=False, description='mdframed')
w_pkg_media9 = widgets.Checkbox(value=False, description='media9')

stage3 = widgets.VBox([
    widgets.HTML('<h3>Stage 3: 詳細 + パッケージ</h3>'),
    w_titlepage, w_grade_box, w_subm_date,
    w_toc, w_toc_depth, w_abstract,
    w_body, w_bibliography, w_bib_style,
    w_main_filename,
    widgets.HTML('<hr><b>パッケージ</b>'),
    w_pkg_preset,
    widgets.HTML('<i>↓ プリセット=カスタム のときのみ反映:</i>'),
    w_pkg_math, w_pkg_siunitx, w_pkg_figures, w_pkg_multicol, w_pkg_algo2e,
    w_pkg_minted, w_pkg_listings, w_pkg_pdfpages, w_pkg_mdframed, w_pkg_media9,
])
display(stage3)"""),

    md("""### B-4. フォーム値 → ReportConfig ヘルパ"""),

    code("""def parse_coauthors(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(maxsplit=1)
        if len(parts) == 2:
            out.append((parts[0], parts[1]))
    return out


def _opt(text: str) -> str | None:
    text = text.strip()
    return text or None


def build_config_from_widgets() -> ReportConfig:
    rtype = ReportType(w_type.value)
    profile = BuildProfile(w_profile.value)

    meta = ReportMeta(
        folder_name=w_folder.value.strip(),
        title=_opt(w_title.value),
        author_name=_opt(w_author_name.value),
        author_id=_opt(w_author_id.value),
        activity_date=_opt(w_activity_date.value),
        advisor=_opt(w_advisor.value),
        group_number=_opt(w_group.value),
        coauthors=parse_coauthors(w_coauthors.value),
        report_series=_opt(w_report_series.value),
        header_right=_opt(w_header_right.value),
    )
    layout = ReportLayout(
        paper_size=w_paper.value, font_size=w_font_size.value,
        margin_top=w_margin_top.value, margin_bottom=w_margin_bottom.value,
        margin_left=w_margin_left.value, margin_right=w_margin_right.value,
        baselinestretch=w_baseline.value, main_font=w_main_font.value,
        columns=w_columns.value,
        link_color=w_link.value, cite_color=w_cite.value, url_color=w_url.value,
    )
    if w_pkg_preset.value == 'custom':
        packages = PackageOptions(
            math_basic=w_pkg_math.value, siunitx=w_pkg_siunitx.value,
            figures=w_pkg_figures.value, multicol=w_pkg_multicol.value,
            algorithm2e=w_pkg_algo2e.value, minted=w_pkg_minted.value,
            listings=w_pkg_listings.value, pdfpages=w_pkg_pdfpages.value,
            mdframed=w_pkg_mdframed.value, media9=w_pkg_media9.value,
        )
    else:
        packages = PACKAGE_PRESETS[w_pkg_preset.value]
    features = ReportFeatures(
        titlepage=w_titlepage.value, titlepage_grade_box=w_grade_box.value,
        submission_date_row=w_subm_date.value,
        table_of_contents=w_toc.value, toc_depth=w_toc_depth.value,
        abstract=w_abstract.value, body_template=w_body.value,
        bibliography=w_bibliography.value, bib_style=w_bib_style.value,
        packages=packages, main_filename=w_main_filename.value,
    )
    return ReportConfig(meta=meta, report_type=rtype, layout=layout,
                        features=features, profile=profile)"""),

    md("""### B-5. プレビュー / 生成 + VSCode 起動"""),

    code("""preview_btn = widgets.Button(description='プレビュー', button_style='info', icon='eye')
preview_out = widgets.Output()

def on_preview(_btn):
    with preview_out:
        clear_output()
        try:
            cfg = build_config_from_widgets()
        except Exception as e:
            print(f'[error] {e}')
            return
        print(f'種別     : {cfg.report_type.display_name}')
        print(f'重さ     : {cfg.profile.recipe_name}')
        print(f'パッケージ: {[k for k, v in cfg.features.packages.__dict__.items() if v]}')
        print()
        print('=' * 60); print('  main.tex'); print('=' * 60)
        print(render_main_tex(cfg))
        print('=' * 60); print('  settingfiles/variables.tex'); print('=' * 60)
        print(render_variables_tex(cfg.meta, cfg.layout))

preview_btn.on_click(on_preview)
display(preview_btn, preview_out)

dest_input = widgets.Text(value='reports', description='生成先:',
                          style={'description_width': '80px'})
force_check = widgets.Checkbox(value=False, description='上書きする (force)')
open_check = widgets.Checkbox(value=True, description='VSCode で開く')
generate_btn = widgets.Button(description='生成', button_style='success', icon='check')
generate_out = widgets.Output()

def on_generate(_btn):
    with generate_out:
        clear_output()
        try:
            cfg = build_config_from_widgets()
            result = generate_report(cfg, dest_root=dest_input.value, force=force_check.value)
            _save_cache(cfg)
            _save_user_profile(cfg.meta)
        except FileExistsError as e:
            print(f'[error] {e}')
            print('  → 上書きするには force チェックを ON にして再実行')
            return
        except Exception as e:
            print(f'[error] {type(e).__name__}: {e}')
            return
        display(Markdown(f'**生成完了:** `{result.path}`'))
        for f in result.files_written:
            print(f'  ✓ {f}')
        if open_check.value:
            if open_in_vscode(result.path):
                print(f'\\n✓ VSCode を起動: code {result.path}')
            else:
                print(f'\\n! `code` コマンド未検出。手動で: code {result.path}')

generate_btn.on_click(on_generate)
display(widgets.HBox([dest_input, force_check, open_check, generate_btn]), generate_out)

# --- Save as preset ---
save_name_input = widgets.Text(placeholder='例: 電気電子R1', description='プリセット名:',
                               style={'description_width': '90px'})
save_preset_btn = widgets.Button(description='Save as preset', button_style='warning', icon='save')
save_preset_out = widgets.Output()

def on_save_preset(_btn):
    with save_preset_out:
        clear_output()
        name = save_name_input.value.strip()
        if not name:
            print('プリセット名を入力してください')
            return
        try:
            cfg = build_config_from_widgets()
        except Exception as e:
            print(f'[error] config 構築失敗: {e}')
            return
        try:
            path = save_preset(name, cfg)
        except Exception as e:
            print(f'[error] {e}')
            return
        print(f'✓ プリセット 「{name}」 を保存: {path}')
        # ドロップダウン再描画
        try:
            _refresh_preset_dropdown()
            preset_select.value = name
            print(f'  ↑ B-0 のドロップダウンに反映しました')
        except Exception:
            pass

save_preset_btn.on_click(on_save_preset)
display(widgets.HBox([save_name_input, save_preset_btn]), save_preset_out)"""),

    md("""---

## C. (おまけ) Python で直接構成

最も再現性が高い方式。設定をコードに残しておけば、後から同じ構成で再生成しやすい。"""),

    code("""example_cfg = ReportConfig(
    report_type=ReportType.LAB,
    meta=ReportMeta(
        folder_name='example-via-code',
        title='ホール効果',
        author_name='山田 太郎',
        author_id='082300000',
        activity_date='2026-05-15',
        advisor='山田 太郎',
        group_number='32班',
        header_right='電気電子情報工学実験第1レポート',
    ),
    layout=ReportLayout(paper_size='a4paper', font_size='11pt'),
    features=default_features_for(ReportType.LAB, BuildProfile.MEDIUM),
    profile=BuildProfile.MEDIUM,
)
# 実行はコメントアウト解除:
# result = generate_report(example_cfg, dest_root='reports', force=True)
# open_in_vscode(result.path)
# print(result.path)"""),
]


def main() -> int:
    notebook = {
        "cells": CELLS,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.10",
            },
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    # repo root = scripts/.. なので parents[1]
    out = Path(__file__).resolve().parents[1] / "new_report.ipynb"
    out.write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {out} ({len(CELLS)} cells)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# verified: unbuffered
