// Shared by the local workspace and standalone workflow reports.
const workflowLanguage = (() => {
  const key = 'tekigo.workflow.language';
  let current = 'en';
  try {
    const saved = localStorage.getItem(key);
    if (saved === 'ja' || saved === 'en') current = saved;
  } catch { /* Selection still works when browser storage is unavailable. */ }

  const select = document.getElementById('language');
  const bindings = [];
  for (const [attribute, property] of [
    ['data-en', 'textContent'], ['data-placeholder-en', 'placeholder'], ['data-aria-en', 'ariaLabel']
  ]) {
    for (const node of document.querySelectorAll('[' + attribute + ']')) {
      bindings.push({node, property, ja: node[property], en: node.getAttribute(attribute)});
    }
  }

  function text(ja, en) { return current === 'en' ? en : ja; }
  function apply() {
    document.documentElement.lang = select.value = current;
    select.setAttribute('aria-label', text('表示言語', 'Display language'));
    for (const {node, property, ja, en} of bindings) node[property] = text(ja, en);
  }
  select.onchange = () => {
    current = select.value;
    try { localStorage.setItem(key, current); } catch { /* Storage is optional. */ }
    apply();
    window.dispatchEvent(new Event('workflow-language-change'));
  };
  apply();
  return {text, get code() { return current; }};
})();
const t = workflowLanguage.text;

// Reviewed workflow criteria and limitations may contain a Japanese / English pair.
function workflowPair(value) {
  const split = value.indexOf(' / ');
  if (split < 0 || !/[ぁ-ヿ一-龯]/.test(value.slice(0, split))) return value;
  return t(value.slice(0, split), value.slice(split + 3));
}

// Keep the original diagnostic for the English view. Messages from libraries and
// imported code can vary, so the Japanese fallback explains how to see the detail.
function workflowMessage(message, isError) {
  const localized = workflowPair(message);
  if (!isError || workflowLanguage.code === 'en' || /[ぁ-ヿ一-龯]/.test(localized)) return localized;
  const errors = {
    'Failed to fetch': 'ローカルサーバーに接続できません。接続を確認してください。',
    'Select a source directory.': 'ソースフォルダーを選択してください。',
    'No supported source or configuration files were selected.': '対応するソースファイルまたは設定ファイルを選択してください。',
    'Select at most 64 MiB per import.': '一度に参照できるファイルの合計は 64 MiB までです。',
    'Select at most 5,000 source files.': 'ソースファイルは 5,000 件以内で選択してください。',
    'The specified Python package was not found in the selected source.': '指定した Python パッケージがフォルダー内に見つかりません。',
    'Multiple packages found. Enter the product package path relative to the selected folder.': '複数のパッケージが見つかりました。対象パッケージの相対パスを入力してください。',
    'Approve documents and reload the experimental import page.': '文書を承認してから試験用ソース参照画面を再読み込みしてください。',
    'Select both document files.': 'Excel と PDF の両方を選択してください。',
    'Select an Excel and a PDF within 10 MiB each.': 'Excel と PDF をそれぞれ 10 MiB 以内で選択してください。',
    'Select one .xlsx and one .pdf, each within 10 MiB.': '10 MiB 以内の .xlsx と .pdf を一つずつ選択してください。',
    'Select a PDF with 1–50 pages.': '1～50 ページの PDF を選択してください。',
    'The workflow PDF must be readable and unencrypted.': '暗号化されていない、読み取り可能な PDF を選択してください。',
    'Another review already approved different edits. Prepare a new draft.': '別の編集内容が承認されました。新しい下書きを作成してください。',
    'The active documents changed. Prepare a new draft against the current version.': '基準文書が変更されました。最新版から下書きを作成してください。',
    'Codex CLI is required for AI testing. Install it and sign in before importing.': 'AI テストには Codex CLI が必要です。インストールしてログインしてください。',
    'AI testing timed out. Import again to retry.': 'AI テストがタイムアウトしました。再度参照してください。',
    'AI test design failed. The Codex usage limit was reached.': 'Codex の使用上限に達したため、AI テストを設計できませんでした。',
    'AI test design failed. Check Codex CLI login and service access.': 'AI テストを設計できませんでした。Codex CLI のログインと接続を確認してください。',
    'AI test design failed. The configured Codex model is unavailable.': '設定された Codex モデルを利用できないため、AI テストを設計できませんでした。'
  };
  return errors[message] || '処理を完了できませんでした。英語表示でエラーの詳細を確認できます。';
}
