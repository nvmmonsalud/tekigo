# 業務フロー網羅状況 / Workflow coverage

[ダッシュボードを開く / Open the dashboard](workflow-dashboard.html)

## 手動インポート / Manual import

```sh
python3 tools/workflow_import.py serve
```

[ローカルのインポート画面 / Local import workspace](http://127.0.0.1:8791/)

通常の画面と CLI では、児童手当の固定基準でソースを解析します。 / The standard page and CLI evaluate source against the fixed child allowance reference.

```sh
python3 tools/workflow_import.py import --source /path/to/project
python3 tools/workflow_import.py analyze IMPORT_ID --run-tests
```

2番目のコマンドは、信頼できるソースの保存済みスナップショットで unittest を実行し、結果を新しい履歴として保存します。製品パッケージの位置が曖昧な場合は、インポート時に `--package relative/path` で指定できます。ソースにテストがある場合は、そのフォルダーも含めてインポートしてください。

The second command runs the trusted snapshot’s unittest suite and saves a new report. Import the directory containing both the package and its tests when execution evidence is needed. Use `--package relative/path` to disambiguate the product package. Other accepted source languages can be stored, with a language-adapter status.

保存先は `~/Tekigo/imports/` です。`TEKIGO_WORKSPACE` またはサブコマンドの前の `--workspace PATH` で変更できます。各履歴にソース、使用した基準文書の版、入力ハッシュ、解析結果を保存します。外部依存があるテストにはその実行環境も必要です。

Each entry stores the source snapshot, approved document version, fingerprints and analysis result outside the repository by default. Hidden paths, build outputs and dependency directories are skipped. The web form and CLI share the same ingestion function. A future automatic source provider can call it without changing the coverage rules.

## 取込時の AI テスト / AI functional tests on import

通常・試験用のソース取込では、ログイン済みの Codex CLI が選んだソースと基準工程を読み、合成入力と期待値を作ります。実行結果は工程の詳細から確認できます。

Each local web or CLI source import starts a fresh Codex design session using the imported product and its selected reference. Codex can read the selected source through the model service. The agent proposes synthetic sequences of product operations and expected business values. An offline, read-only runner executes these inputs and checks exact results. The report retains the scenario, calls, expectations, actuals, failures and observed function returns. An assertion can pass while the activity remains unverified if the required mapping, outcome or acceptance scope lacks evidence. Untargeted activities receive no agent confirmation.

Install and sign in to the Codex CLI on the machine running the server. The adapters support the child allowance Madoguchi JSON interface and public top-level Python functions with JSON keyword arguments and results. Select trusted source folders. One import makes at most one agent design session (five minutes), up to 24 new scenarios and one 90-second local execution. A dispatcher import can also replay up to 128 saved assertions from a matching fixed-reference `workflow-scenarios.json`. Each assertion or new scenario uses at most 12 calls. Jobs on the same server run one at a time. A failed or unavailable agent is reported as an import error. Unsupported source produces an explicitly untested report. Use `import --static-only` to opt out in the CLI, or `import --run-tests` to run the existing unittest suite. Pull request measurement continues to run that suite independently.

## 文書を使った試験用取込 / Experimental document imports

[基準文書の取込・確認 / Prepare and review documents](http://127.0.0.1:8791/documents)

初回は Excel と PDF を選んで下書きを作成します。機能確認リストの元の行と PDF の工程・分岐・先行工程を確認し、「確認して保存」を押します。以後は試験用ソース取込画面でソースフォルダーだけを選びます。保存済みソースの再計測には当時の文書版を使用します。

Prepare an Excel workbook and a PDF together. Review the checklist by worksheet and row, correct the workflow activities, branches, pages, evidence types and predecessor IDs, then approve the draft. Imports from the experimental source page use that version automatically. Test reruns use the original snapshot’s version.

Install `python3 -m pip install -r tools/requirements-workflow.txt` in the server’s Python environment. For a new PDF, configure `OPENAI_API_KEY` on the server before startup. Optionally set `TEKIGO_VISION_MODEL` to a vision-capable Responses model. Recognition sends the PDF and workbook business IDs and labels with storage disabled. Each draft allows one provider request, at most one per minute per workspace, with no automatic retry. Provider errors and request counts appear in the review screen. The bundled PDF is identified by SHA-256 and reuses its reviewed extraction locally. Source imports use the approved document extraction and a separate AI session for functional test design.

The importer supports the official child allowance feature workbooks and worksheets with the first-row headers `Feature ID`, `Business ID` and `Requirement`. Optional columns are `Business`, `Section` and `English`. Use text cells for identifiers with leading zeros. Business ID `0` denotes Common. Each document can be up to 10 MiB and the PDF can contain 1–50 pages. To prepare files from the command line, run `python3 tools/workflow_import.py prepare --excel FILE.xlsx --pdf FILE.pdf` and open the printed review path.

## PR のテスト計測 / PR test measurement

PR の「Workflow evidence」でテストを実行し、対象コミット・固定基準のハッシュ・工程ごとの実測結果を JSON に保存します。ローカルのソース取込では別に AI テストを実行します。

On each pull request, the Workflow evidence check measures the product tests at the PR head commit. The job summary shows counts for all four verdicts. Download its artifact and extract `workflow-evidence.json` to inspect the results. The report includes fingerprints for the product, PDF, workflow mappings and checklist. Test failures fail the job. On a local checkout the commit identifies HEAD and the fingerprints identify the inputs on disk.

```sh
python3 tools/workflow_evidence.py measure --output workflow-evidence.json
python3 tools/workflow_evidence.py explain 2.1 --report workflow-evidence.json
python3 tools/workflow_evidence.py explain 2.1 --import-id IMPORT_ID
```

省略時は同梱レポートを参照します。 / Without a report or import ID, the lookup reads the bundled report. Each lookup uses the verdict, function locations and test evidence recorded in that snapshot. A production function can run without returning the outcome required by the activity.

## 同梱サンプル / Bundled example

上段のマスは児童手当の8業務、94工程を表します。マスを選ぶと、工程間の関係、対応する製品関数、実行を観測したテストが表示されます。全体のカバレッジは、個々の案件が選んだ経路とは独立して集計します。

Each cell represents one of 94 activities in eight child allowance workflows. Select a cell to inspect its predecessors, successors, source functions and witness tests. The dashboard aggregates product coverage across the suite. A single case can take just one of several valid branches.

## 読み方 / Interpreting the colors

| 状態 / State | 根拠 / Evidence |
|---|---|
| ✓ 緑・対応確認 / Green · Covered | この工程全体に対応付けたすべての関数で、成功したテスト中に結果を観測しました。認定・却下などは該当する結果を個別に照合します。 / Every function mapped to the whole activity returned an observed result during a passing test. Decision-specific mappings require the matching outcome. |
| ◐ 黄・一部対応 / Amber · Partial | 一部の操作のみが対応済み、または必要な証拠の一部のみが存在します。例：支払額の計算を確認しても、支払対象者の抽出は別に検証が必要です。 / The implementation or execution evidence covers part of the activity. Payment calculation and payee selection, for example, require distinct evidence. |
| ○ 青・実行未確認 / Blue · Unverified | 製品関数はありますが、必要な戻り値や分岐結果をテストで確認できていません。 / A mapped function exists, but the test run did not establish the required return or branch outcome. |
| × 赤・実装未対応付け / Red · No code mapped | この工程を実装する製品関数を現在の対応表では特定できません。手作業や外部での送達も含みます。新しい実装があれば対応表で関連付けます。 / The current catalog identifies no product implementation for the activity. This includes manual handovers and external delivery. A new or overlooked implementation needs an explicit mapping. |

分母は原図の各作業枠です。分岐条件は接続と工程グループに、帳票やシステム記号は工程の文脈に反映しています。原図の1ページは機能ツリー、3ページは注記です。注記・法令・全機能要件の適合性はこの割合の対象外です。承認と却下、通知作成と送付、別業務で似た名称の工程は個別に扱います。

The denominator counts the activity boxes on pages 2 and 4–14. Decisions organize paths and groups. Document and system symbols supply context. Page 1 is the function tree and page 3 contains notes. The percentage measures activity coverage; legal compliance and the full requirements workbook have separate criteria. Approval, rejection, notice preparation and delivery each retain their own evidence.

## 同梱サンプルの更新 / Refresh the bundled example

```sh
python3 tools/record_workflow.py
python3 tools/record_workflow.py --check
```

最初のコマンドで製品テスト全件を実行し、成功した場合にレポートを更新します。2番目は再計測し、保存済みレポートとの相違を検出します。いずれも外部 API の呼び出しは0回です。新しい業務対応はカタログの工程に関数と必要な結果を追加し、テストで確認します。

The first command runs the complete product suite and replaces the report after a successful run. The second reruns the measurement and checks the saved snapshot. Both run locally with zero external API requests. To recognize new functionality, add its function and required outcome to the relevant activity and exercise it in a test.

[工程とコードの対応表 / Activity catalog](workflow/catalog.json) · [集計コード / Report generator](../tools/record_workflow.py)

## 業務の選択 / Business selection

インポート画面またはダッシュボードで業務を選ぶと、対象のフロー図と実装機能リストを同じ画面で確認できます。機能IDは仕様上の業務区分で分類します。区分のない機能は、対応付けられた実装関数から業務を特定できた場合に表示します。

Select a business on the import page or dashboard to view its workflow and implementation checklist together. Feature IDs use the specification’s business classification. For features without a classification, the report uses explicit function-to-activity mappings. **All businesses** includes features with no business assignment.

## 共通機能 / Shared functions

「共通」で業務横断の関数と仕様上の共通要件を確認できます。各業務の画面には、その業務が利用する共通関数、呼出元、観測したテストを表示します。

**Common** lists Python product functions reached from at least two classified businesses, plus functions explicitly mapped to a common requirement. It also lists the specification's common requirements and their declared implementation references. Source evidence follows resolvable calls from mapped business functions. Test evidence records an actual caller and callee in the active business call stack. A dynamic call can have test evidence alone. Older snapshots can show source evidence immediately. Rerun their trusted tests to collect caller-level measurements.

## 機能確認リスト / Function checklist

「機能確認リスト」は既存の児童手当仕様 v2.0 の全406機能を対象とします。業務ごとに、実装あり、実装未検出、参照先未検出、実装申告あり、不採用で絞り込めます。実装の照合と指定テストの実行証跡はそれぞれ表示します。

**Function checklist** starts with every feature ID in the fixed v2.0 specification for standard imports and the approved workbook for experimental imports. The bundled v2.0 specification includes 230 common requirements. It joins each ID to the imported product’s manifest and source index. A located Python function counts as implementation found. A manifest reference that cannot be resolved, a route or screen declaration, and explicit non-adoption each have their own status. No implementation found means that this import has no matching implementation mapping. Without a manifest all specification IDs remain visible. Additional product-specific mappings are shown separately by section. The applicability label comes from the specification’s general-municipality classification. Cited test witnesses and business workflow coverage are independent evidence.

## ソースごとの対応と証跡 / Source mappings and case evidence

インポートするソースフォルダーの直下に任意の `workflow-profile.json` を保存できます。承認済みの工程 ID に自社の関数を対応付け、外部の業務テストが取得した順序付き証跡を案件単位で取り込めます。結果は「取込証跡」と表示します。

Place an optional `workflow-profile.json` at the root of the folder you import. Set a stable project name across revisions. Each mapping replaces the function list for that activity. Use an empty list to clear a mapping. Qualified function names are relative to the Python package. Source mappings retain the reference activity’s outcome requirements. External tests can supply case results for any language.

```json
{
  "project": "allowance-service",
  "mappings": {"2.3": ["applications.check_documents"]},
  "cases": [{
    "id": "PAY-RETRY-01",
    "required": ["12.3", "12.4", "12.5", "12.6"],
    "forbidden": [],
    "monitored": ["12.3", "12.4", "12.5"],
    "events": [
      {"step": "12.3", "proof": "receipt"},
      {"step": "12.4", "proof": "record"},
      {"step": "12.5", "proof": "artifact"}
    ]
  }]
}
```

この例では振込不能の受付、訂正、再振込データ作成が確認済みです。提出先の受付確認は未計測です。案件 ID ごとに一つの業務取引を記録し、証跡には個人情報を含めないでください。

Use one transaction per case ID. List required activities and any forbidden branch. Use an optional `optional` list for conditional outputs whose production can be verified when observed. Mark an activity as monitored only when the producer can observe its completion throughout this case. An absent required event then counts as missing. For unmonitored activities, an absent event leaves the result unknown. Record events in observed order, with the corresponding proof type from the workflow activity details. Valid types are `receipt`, `import`, `decision`, `record`, `artifact`, `ack`, and `selection`. Supply these events after validating the actual business result. The example confirms receipt, correction and retry-file creation, and leaves submission unverified.

「前回との差分」は同じプロジェクト、基準文書、パッケージ、計測方式で直近の履歴と比較します。プロジェクト名を省略するとソースフォルダー名を使います。関数の対応変更、工程の状態、案件の証跡・分岐・順序の変化を表示します。

**Changes** compares with the most recent earlier snapshot sharing the project name, document version and reference fingerprint, package path and measurement mode. The folder name is the default project name. Changes in the recorded tests are flagged. Historical reports without case measurements can be reopened by their saved link. Indexed reports include the command to measure that source with tests.
