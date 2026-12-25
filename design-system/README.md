# Tekigo design system (DADS-based)

These are the components the workflow coverage dashboard uses, restyled to the Digital Agency Design System (DADS, デジタル庁デザインシステム), using the values in its Figma design data, v2.18.3. Buttons, select boxes, tabs, chip labels, colors, type and radii come from DADS. Page layout is Tekigo's own and does not follow the DADS layout rules.

[Preview the components](index.html) (open the file in a browser; it has no dependencies or network requests).

| File | Purpose |
|---|---|
| `tokens.json` | Source of truth. DADS values under `dads.*`, Tekigo aliases under `tekigo.*` ([DTCG](https://www.designtokens.org/) format). |
| `tokens.css` | Generated CSS custom properties. Do not edit by hand. |
| `components.css` | Component classes (`tk-*`). Requires `tokens.css`. |
| `build_tokens.py` | Regenerates `tokens.css`; `--check` fails when it is stale. Stdlib only. |
| `index.html` | Component gallery. |

```sh
python3 design-system/build_tokens.py
python3 design-system/build_tokens.py --check
```

## Components

| Class | DADS source | Spec |
|---|---|---|
| `tk-button--solid`, `tk-button--outlined` | ボタン (Button), Size=Small | 36px, radius 6, padding 6/12, Oln-16B-100. Solid = Key/900; hover Key/1000; active Key/1200. Outlined = white + Key/900 border; hover Key/200 fill. Hover adds underline, as in DADS. |
| `tk-select` | セレクトボックス (Select Box) | 48px, radius 8, 1px SolidGray/600 border, Oln-16N-100, 16px chevron. |
| `tk-tabs`, `tk-tab` | タブ (Tab), Position=Top | 16px padding, Dns-16N-120, selected Dns-16B-120 + 6px Key/1000 mark, SolidGray/420 base line. |
| `tk-chip` + `tk-status--*` | チップラベル (Chip Label), Style=Filled 1 | 32px, radius 8, padding 4/8, Oln-16N-100. |
| `tk-panel` | カード (Card) | White, 1px SolidGray/420, radius 16, 16/24 padding. |
| `tk-link` | リンク text styles | Key/900, underline; hover Key/1000 with a 3px underline. |
| `tk-stat` | Tekigo | Card + 6px status mark (the DADS tab mark), Std-32B-150 value. |
| `tk-cell` | Tekigo | 40×24, radius 4, status fill/border, Oln-14B-100 glyph. Selected: 2px Key/900 outline. |
| `tk-node` | Tekigo | 216px, radius 8, status surface/border, Dns-16B-120 title. Selected: 2px Key/900 + Elevation/1. |

## Coverage status colors

Each status uses one DADS Chip Label (Filled 1) color family. Matrix cells use the 100 step so the grid stays readable at small sizes.

| Status | DADS family | Fill (cell) | Surface (node, chip) | Border | Text |
|---|---|---|---|---|---|
| ✓ 対応確認 Covered | Green | Green/100 `#c2e5d1` | Green/50 `#e6f5ec` | Green/800 `#197a4b` | Green/900 `#115a36` |
| ◐ 一部対応 Partial | Yellow | Yellow/100 `#fff0b3` | Yellow/50 `#fbf5e0` | Yellow/1000 `#806300` | Yellow/1100 `#6e5600` |
| ○ 実行未確認 Unverified | Light Blue | LightBlue/100 `#dcf0ff` | LightBlue/50 `#f0f9ff` | LightBlue/800 `#0066be` | LightBlue/900 `#0055ad` |
| × 実装未対応付け No code mapped | Red | Red/100 `#ffdada` | Red/50 `#fdeeee` | Red/900 `#ce0000` | Red/1000 `#a90000` |

Unverified uses Light Blue rather than the Key blue so status never looks like an interactive control.

Never rely on color alone: every status also carries a glyph (✓ ◐ ○ ×) and a label.

## Figma

The same tokens and components are in the Tekigo Figma file, page "Tekigo":

- Variable collection **DADS v2.18.3** (DADS color names, `Tekigo/Status/*` aliases, `BorderRadius/*`) and text styles under **DADS/**.
- Frame **Tekigo × DADS · components** holds the component sets Button, Select box, Tab item, Chip label · status, Coverage cell, Flow node and Stat card, plus Info button and Info popup.
- Frame **業務フロー網羅状況 · 日本語 (1440)** is the dashboard for Japanese users, with no English text. Frame **Workflow coverage · English (1440)** is the English-only version for presentations. Each is a prototype starting point.
- In both frames, an info button (i) sits next to each of the eight workflow names and the graph title. Tapping it opens a **Popup · JA/EN · …** overlay explaining the government term. The overlay closes from its × button or by tapping outside the card. The explanations summarize 機能要件 v2.0 (`data/spec/v2.0.json`, chapters 1–8) and the こども家庭庁 業務フロー chart (`data/raw/workflow/`), and each popup cites its chapter and page.

## Notes

- Fonts: DADS specifies Noto Sans JP and Noto Sans Mono. The CSS lists them first with system fallbacks and loads no web fonts, so the dashboard keeps working offline. In Figma, Roboto Mono stands in for Noto Sans Mono, which that file doesn't have.
- Values were read from the DADS Figma community file (v2.18.3). Check the DADS terms of use before redistributing the design data outside this repository.
