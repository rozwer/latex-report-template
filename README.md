# latex-report-template

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org)
[![LuaLaTeX](https://img.shields.io/badge/LaTeX-LuaLaTeX-green.svg)](https://www.luatex.org/)

> **English summary**: An interactive Python CLI / Jupyter notebook tool for generating Japanese LaTeX report templates (LuaLaTeX + japanese-otf).
> Pick a report type (lab / assignment / essay / free) × build weight (light / medium / full) × package preset, fill out optional metadata, and get a self-contained folder with `main.tex`, `settingfiles/`, `.latexmkrc`, and `.vscode/settings.json` ready to build.
> Saves named presets and per-user defaults locally so each new report takes only a handful of inputs.

LaTeX レポートを **対話的に生成** できる Python ツール。
種別 (実験 / 課題 / エッセイ / 自由) × 重さ (軽量 / 中量 / 完全) × パッケージプリセット の
3 軸で構成を組み立て、`settingfiles/` / `main.tex` / `.latexmkrc` / `.vscode/` まで揃った
1 フォルダを書き出します。

主な対象は LuaLaTeX + 日本語 OTF を使う学生レポート (実験 / 課題 / 卒論)。

## 同梱ファイル

| ファイル | 役割 |
|---|---|
| `new_report.py` | コア。CLI / 純関数 / 対話ダイアログ / プリセット |
| `new_report.ipynb` | Notebook 版 (対話ダイアログ + ウィジェットフォーム) |
| `scripts/build_notebook.py` | `.ipynb` 再生成スクリプト (開発時のみ) |
| `check_env.py` | 環境診断 (TeX エンジン・パッケージ・VSCode の有無) |

---

## クイックスタート

### 1. 環境チェック

```bash
python3 check_env.py
```

WSL/Ubuntu で不足があれば:
```bash
python3 check_env.py --fix      # apt install を順次実行
```

最低限必要なもの:
- `lualatex`, `latexmk`
- 日本語パッケージ: `texlive-lang-japanese`
- 推奨セット: `texlive-latex-extra`, `texlive-science`, `texlive-fonts-extra`
- VSCode + `james-yu.latex-workshop` 拡張

### 2. レポート生成

**A. CLI 対話モード (推奨)**

```bash
python3 new_report.py
```

矢印キーで選択、各項目を順次入力 (空 Enter で省略)。生成後に `code <folder>` で
VSCode が自動起動します。

**B. Notebook (GUI フォーム)**

```bash
pip install ipywidgets jupyter
jupyter notebook new_report.ipynb
```

ToggleButtons + Checkbox + テキスト入力のフォームに記入 → 「生成」ボタン。
プリセットの読込/保存もボタン1つ。

**C. CLI 非対話モード (CI / 自動化)**

```bash
python3 new_report.py --no-prompt --preset 電気電子R1 \
    --folder-name R5 --title "ジョセフソン効果" --activity-date "2026-06-10" \
    --open --force
```

---

## 主要な設計

### レポート種別 × 重さ

| 種別 | titlepage ラベル | 想定 |
|---|---|---|
| 実験レポ (`lab`) | 実験題目 / 実験実施日 / 指導教員 / 共同実験者 / 受付枠あり | 学生実験 |
| 課題レポ (`assignment`) | 課題名 / 提出日 / 担当教員 | 講義課題 |
| 論文・エッセイ (`essay`) | 題目 / 執筆日 / 指導教官 | 卒論・自由レポ |
| 自由 (`free`) | タイトル / 日付 / 担当者 | 汎用 |

| 重さ | recipe (Ctrl+S) | 訊く項目 |
|---|---|---|
| 🚀 軽量 | `lualatex × 1` | フォルダ + タイトル + 著者 |
| 🖼 中量 | `lualatex × 2` | + 学籍番号 / 実施日 / 担当者 / 右ヘッダー / シリーズ名 |
| 📚 完全 | `latexmk + bibtex` | + 班番号 / 共著者 / bibliography |

### パッケージプリセット

| プリセット | math | siunitx | figures | algo2e | minted |
|---|---|---|---|---|---|
| 文系・エッセイ | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| 理工系・実験 (default) | ✅ | ✅ | ✅ | ✅ | ⬜ |
| プログラミング | ✅ | ⬜ | ✅ | ✅ | ✅ |
| フル装備 | ✅ | ✅ | ✅ | ✅ | ✅ |
| カスタム | 各項目 y/N で個別選択 | | | | |

foundational (常時 ON, 訊かない): geometry / luatexja / fontspec / fancyhdr / hyperref / xcolor / array

---

## 生成される構造

```
reports/<folder_name>/
├── main.tex                   # メインファイル (拡張子・名称は変更可)
├── settingfiles/
│   ├── variables.tex          # メタデータ → \newcommand
│   ├── preamble.tex           # \usepackage 群 (パッケージ選択を反映)
│   └── titlepage.tex          # 値が入っている行だけ表に並ぶ (任意)
├── .latexmkrc                 # 全文埋め込み (WSL/macOS/Win 自動分岐)
├── .vscode/settings.json      # 3 recipe + recipe.default = 重さ
├── .gitignore
├── bib/references.bib
└── data/.gitkeep
```

**特徴:**
- **shared/ なし、各レポートが完全自己完結**。フォルダごとコピーしても壊れない
- 値が空の `\newcommand` は出力されるが、titlepage 表からは行ごと消える
- `Ctrl+Shift+Alt+S` で Recipe 切替メニュー (軽量↔中量↔完全)

---

## 3 層デフォルト

```
プリセット (preset)        ← --preset NAME で明示読込
   ↑ 上書き
last_inputs (前回値)        ← 自動保存、毎回更新
   ↑ 上書き
user_profile (個人情報)    ← 滅多に変わらない値の永続化
   ↑ デフォルト
hardcoded                  ← 「32班」「電気・電子工学実験報告書」など
```

**保存先**: スクリプトと同じディレクトリ直下の `.latex-report/` 配下。

旧バージョン (`~/.config/latex-report-template/`) からは初回起動時に自動コピー移行されます (旧側はそのまま残るので、不要なら手動で削除)。

| ファイル | 内容 | 更新タイミング |
|---|---|---|
| `last_inputs.{yaml,json}` | 全フィールド | 毎回の生成成功後 |
| `user_profile.{yaml,json}` | author_name / author_id / group_number / advisor | 毎回上書き (空値はスキップ) |
| `presets/<NAME>.{yaml,json}` | full ReportConfig + `re_prompt_fields` | 明示保存時 |

**フォーマット**: `pip install pyyaml` がしてあれば **YAML** で保存 (より見やすい)、なければ JSON にフォールバック。読込時は `.yaml` / `.yml` / `.json` を自動判定するので、混在しても OK。

YAML 例:
```yaml
schema_version: '1'
saved_at: '2026-05-02T15:00:00'
name: 電気電子R1
re_prompt_fields:
- folder_name
- title
- activity_date
- header_right
report_type: lab
profile: medium
meta:
  folder_name: R1
  title: ホール効果
  author_name: 山田 太郎
  author_id: '082300000'
  ...
```

---

## プリセット運用

### 保存

**CLI (一発)**:
```bash
python3 new_report.py --save-preset 電気電子R1
# → 生成後に保存される (再入力フィールドはデフォルトの folder/title/date/header)
```

**CLI (対話)**:
生成後に `この設定をプリセットとして保存? [y/N]: y` → 名前 + 再入力フィールド選択。

**Notebook**: B-5 セルの `[Save as preset]` ボタン。

### 読込

**CLI**:
```bash
python3 new_report.py --preset 電気電子R1
# → 再入力フィールドだけ訊かれる (folder, title, date, header)
```

**メニュー**: presets が 1 件以上あれば、引数なし起動時に選択メニューが出る。

**Notebook**: B-0 セルのドロップダウン → `[読込]` ボタン。

### 一覧 / 削除 / エクスポート / インポート

```bash
python3 new_report.py --list-presets
python3 new_report.py --delete-preset 電気電子R1
python3 new_report.py --export-preset 電気電子R1 --export-to ./shared.json
python3 new_report.py --import-preset ./shared.json --as-name チーム共有
```

`presets/*.json` は単なる JSON ファイルなので、手で編集 / コピーしても OK。

### 再入力フィールドのカスタマイズ

プリセット保存時に対話で選択可能:

```
再入力フィールド (preset 読込時に毎回訊く)
デフォルト: folder_name, title, activity_date, header_right
デフォルトのまま使う? [Y/n]: n

各候補について y/N で選択:
  folder_name        → Y (必須)
  title              → Y
  author_name        → N (preset 値を継承)
  ...
  advisor            → y (実験ごとに変わる場合に追加)
```

---

## CLI フラグ一覧

| フラグ | 用途 |
|---|---|
| `--dest DIR` | 生成先 (default: `reports`) |
| `--force` | 既存フォルダを上書き |
| `--no-cache` | last_inputs.json を無視 |
| `--open` / `--no-open` | VSCode 自動起動の opt-in / opt-out |
| `--list-presets` | プリセット一覧 |
| `--preset NAME` | プリセット読込 (短縮入力) |
| `--save-preset NAME` | 生成後に保存 (確認なし) |
| `--no-prompt` | 完全自動 (要 `--preset` + `--folder-name`) |
| `--folder-name FOLDER` | --no-prompt 時の必須引数 |
| `--title TITLE` | override |
| `--activity-date DATE` | override |
| `--header-right HEADER` | override |
| `--advisor ADVISOR` | override |
| `--export-preset NAME [--export-to PATH]` | プリセット書き出し |
| `--import-preset PATH [--as-name NAME]` | プリセット取り込み |
| `--delete-preset NAME` | プリセット削除 |

---

## ビルド (生成済みレポート内で)

```bash
cd reports/R1/

# 軽量 (1 パス)
lualatex main.tex

# 中量 (2 パス、参照解決)
lualatex main.tex && lualatex main.tex

# 完全 (latexmk + bibtex)
latexmk -r .latexmkrc main.tex
```

VSCode で開いていれば `Ctrl+S` で `recipe.default` (生成時に選択した重さ) が走ります。
`Ctrl+Shift+Alt+S` で別 recipe に切替可能。

---

## トラブルシューティング

### `mdframed.sty が見つかりません` などの不足エラー

```bash
# WSL/Ubuntu
sudo apt install texlive-latex-extra texlive-science texlive-fonts-extra
# または
python3 check_env.py --fix
```

### `minted` 利用時に `Missing Pygments output` エラー

minted は外部ツール `pygmentize` を呼ぶため `--shell-escape` が必要。
本テンプレートでは `packages.minted=True` のときに `.vscode/settings.json` の
recipes に `-shell-escape` を自動付与します。CLI 直接実行時は手動で:

```bash
lualatex --shell-escape main.tex
```

`pygmentize` が無い場合:
```bash
pip install pygments
```

### `bibtex: I found no \citation commands`

`packages.bibliography=False` (デフォルト) で `\bibliography` 行はコメントアウトされます。
`bibliography=True` に切り替えると `\nocite{*}` + プレースホルダエントリで初回ビルドが
通るように調整済み。実引用を書き始めたら placeholder と nocite を削除して構いません。

### `code` コマンドが見つからない

VSCode の Command Palette → "Shell Command: Install 'code' command in PATH" を実行。
WSL の場合は Windows 側 VSCode の `code` が PATH に入ることが多いので、`which code`
で確認。

### Notebook で widget が表示されない

```bash
pip install ipywidgets
jupyter nbextension enable --py widgetsnbextension
# Jupyter Lab の場合
pip install jupyterlab_widgets
```

---

## 開発者向け: 純関数 API

`new_report.py` の関数を直接呼ぶことで、対話なしでテンプレを組み立てられます。

```python
from new_report import (
    ReportType, ReportMeta, ReportLayout, ReportFeatures,
    BuildProfile, ReportConfig,
    generate_report, default_features_for,
    render_main_tex, render_variables_tex,
)

cfg = ReportConfig(
    report_type=ReportType.LAB,
    meta=ReportMeta(
        folder_name="R1",
        title="ホール効果",
        author_name="山田 太郎",
        author_id="082300000",
        activity_date="2026-05-15",
        advisor="山田 太郎",
    ),
    layout=ReportLayout(paper_size="a4paper", font_size="11pt"),
    features=default_features_for(ReportType.LAB, BuildProfile.MEDIUM),
    profile=BuildProfile.MEDIUM,
)

# プレビュー (書き出さず)
print(render_main_tex(cfg))

# 生成
result = generate_report(cfg, dest_root="reports", force=True)
print(result.path, result.files_written)
```

**利点**: テストしやすい / Jupyter から呼べる / バッチ処理に組み込める。

---

## 削除した friend's 元 zip との対応

旧テンプレ (`latex - コピー.zip`) からの主な改善点:

| 項目 | 元 | 新 |
|---|---|---|
| ファイル重複 | 各レポに preamble/titlepage/.latexmkrc コピー | 自己完結だが SSOT は new_report.py |
| 設定ドリフト | R3 だけ `\usepackage{float}` 追加で他は古い | 統合済み |
| `\usepackage{luatexja}` | 2 回読込 | 1 回 |
| Win 専用 PowerShell コマンド | `.vscode/keybindings.json` に直書き | OS 自動分岐 |
| `deleteFlsFiles.js` (Node 必須) | 同梱 | latexmk の `$clean_ext` で代替、廃止 |
| 共同実験者 | titlepage.tex に直書き | `\coauthors` マクロで variables 経由 |
| `\bibliography{}` | cite なしで bibtex エラー | デフォルトでコメントアウト or `\nocite{*}` |
| `minted` / `media9` / `mdframed` | 必須扱い | OFF デフォルト + プリセット対応 |
| クラス | `extarticle 9pt a3paper` | a4paper / 11pt がデフォルト (override 可) |
| 対話的生成 | なし (フォルダコピー → variables 編集) | あり |
| 環境診断 | なし | `check_env.py` |
