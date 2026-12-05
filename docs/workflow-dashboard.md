# 業務フロー網羅状況 / Workflow coverage

[ダッシュボードを開く / Open the dashboard](workflow-dashboard.html)

## 手動インポート / Manual import

```sh
python3 tools/workflow_import.py serve
```

[ローカルのインポート画面 / Local import workspace](http://127.0.0.1:8791/)

児童手当の業務フローは固定です。ソースフォルダーを選び、「インポート」を押してください。履歴からレポートを開くと、そのソースと固定の94工程との対応を確認できます。インポート時は静的解析を行い、対応する関数が見つかった工程はテスト計測まで「実行未確認」と表示します。

The fixed reference is the 94-activity child allowance workflow. Select a source folder, import it, then open the report from history. The importer indexes Python functions. A matching function remains unverified until tests provide evidence.

```sh
python3 tools/workflow_import.py import --source /path/to/project
python3 tools/workflow_import.py analyze IMPORT_ID --run-tests
```

2番目のコマンドは、信頼できるソースの保存済みスナップショットで unittest を実行し、結果を新しい履歴として保存します。製品パッケージの位置が曖昧な場合は、インポート時に `--package relative/path` で指定できます。ソースにテストがある場合は、そのフォルダーも含めてインポートしてください。

The second command runs the trusted snapshot’s unittest suite and saves a new report. Import the directory containing both the package and its tests when execution evidence is needed. Use `--package relative/path` to disambiguate the product package. Other accepted source languages can be stored, with a language-adapter status.

保存先は `~/Tekigo/imports/` です。`TEKIGO_WORKSPACE` またはサブコマンドの前の `--workspace PATH` で変更できます。各履歴にソース、固定文書の識別情報、入力ハッシュ、解析結果を保存します。外部依存があるテストにはその実行環境も必要です。

Each entry stores the source snapshot, fixed reference identity, fingerprints and analysis result outside the repository by default. Hidden paths, build outputs and dependency directories are skipped. The web form and CLI share the same ingestion function. A future automatic source provider can call it without changing the coverage rules.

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

## コードの範囲 / Code scope

「コード」ビューでは、作業ツリー内のソースファイルと、`jidou-kit/jidou_kit` 配下の全製品関数を確認できます。各関数から対応工程に戻れます。補助関数の呼出も計測します。テスト、検証器、オラクル、録画済みの生成例、動画素材に同じロジックがあっても、それだけで製品工程を緑にしません。

The Code inventory lists repository source files and all declared functions in the child allowance product package, including helpers with no direct activity mapping. Function entry counts how many distinct tests called the function. Activity evidence requires a result from the mapped function. The prover, oracle, test fixtures, recorded copies and presentation code are indexed separately from the deployed business implementation.

## 同梱サンプルの更新 / Refresh the bundled example

```sh
python3 tools/record_workflow.py
python3 tools/record_workflow.py --check
```

最初のコマンドで製品テスト全件を実行し、成功した場合にレポートを更新します。2番目は再計測し、保存済みレポートとの相違を検出します。いずれも外部 API の呼び出しは0回です。新しい業務対応はカタログの工程に関数と必要な結果を追加し、テストで確認します。

The first command runs the complete product suite and replaces the report after a successful run. The second reruns the measurement and checks the saved snapshot. Both run locally with zero external API requests. To recognize new functionality, add its function and required outcome to the relevant activity and exercise it in a test.

[工程とコードの対応表 / Activity catalog](workflow/catalog.json) · [集計コード / Report generator](../tools/record_workflow.py)
